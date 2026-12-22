"""Adaptador do TikTok (Content Posting API, Direct Post com FILE_UPLOAD): init, envio em partes e
consulta de estado (RF-10, RN-11). Só API oficial (RN-12).

Protocolo (docs oficiais lidas em 2026-12-16; ver `docs/INTEGRACOES.md`, seção TikTok):
1. Init: POST `/v2/post/publish/video/init/` com `post_info` (legenda em `title`, `privacy_level`)
   e `source_info` (`FILE_UPLOAD`, `video_size`, `chunk_size`, `total_chunk_count`). A resposta
   traz `publish_id` e `upload_url` (válida por 1 h).
2. Envio: PUT em `upload_url`, uma parte por vez, com `Content-Range: bytes a-b/total`. A rede
   responde 206 nas partes intermediárias e 201 na última. Sem `Authorization` nesse PUT.
3. Estado: consulta do `publish_id` até `PUBLISH_COMPLETE` ou `FAILED`. O endpoint de consulta
   NÃO foi conferido na doc (a página respondeu 404); ver `tests/contract/tiktok/README.md`.

Cliente não auditado: enquanto o app não passa na auditoria, o TikTok recusa publicação pública
(403 `unaudited_client_can_only_post_to_private_accounts`). A escolha do usuário vai como está e a
recusa vira erro claro (decisão de F3-2-T02). Não há agendamento nativo (RN-07): o despacho publica
no horário.

Retomada (RN-11): o `publish_id` é guardado em `sessao` logo após o init e marcado antes do PUT
da última parte. Falha antes disso: a nova tentativa faz um init novo, porque a doc não documenta
retomada por byte e a `upload_url` expira em 1 h. Falha depois (201 perdido ou motor caído): o
TikTok pode ter o vídeo inteiro, então a tentativa consulta esse `publish_id` e só faz init novo
se o estado for `FAILED` ou `uploaded_bytes` for menor que o arquivo daquele envio. A troca de
etapas e a publicação recriada de uma cancelada levam essa marca (R9-2). Depois do 201 o ID entra
em `video_id` e a tentativa só acompanha o estado.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from youchannel_engine.jobs.errors import (
    QuotaExceededError,
    TemporaryJobError,
    TokenRecusadoError,
)
from youchannel_engine.publishers.base import (
    EstadoPublicacao,
    PedidoPublicacao,
    ResultadoEnvio,
    Retomada,
)
from youchannel_engine.publishers.youtube import (
    PublisherRejectedError,
    Transporte,
    transporte_urllib,
)

INIT_URL = "https://open.tiktokapis.com/v2/post/publish/video/init/"
# Endpoint de consulta NÃO conferido na doc nesta sessão (decisão de F3-2-T02).
STATUS_URL = "https://open.tiktokapis.com/v2/post/publish/status/fetch/"
MIME_VIDEO = "video/mp4"
CHUNK_BYTES = 10 * 1024 * 1024  # doc: partes de no mínimo 5 MB; a última pode ser maior
TIMEOUT_SECONDS = 120.0
LEGENDA_MAXIMA_UTF16 = 2200  # "Maximum: 2,200 UTF-16 runes" (INTEGRACOES.md)
PRIVACIDADE = {"private": "SELF_ONLY", "public": "PUBLIC_TO_EVERYONE"}
ESTADO_PUBLICADO = "PUBLISH_COMPLETE"
ESTADO_FALHOU = "FAILED"
TENTATIVAS_ESTADO = 40
# Doc: 6 requisições por minuto por token. 15 s entre consultas fica abaixo disso.
INTERVALO_ESTADO_S = 15.0
# Prefixo da `sessao` quando a última parte já saiu: o envio pode ter completado (R8-3).
ULTIMA_PARTE_ENVIADA = "ultima-parte:"
CODIGO_NAO_AUDITADO = "unaudited_client_can_only_post_to_private_accounts"
CODIGOS_LIMITE_DIARIO = frozenset({"reached_active_user_cap", "spam_risk_too_many_posts"})
CODIGO_TOKEN_INVALIDO = "access_token_invalid"
CODIGO_SEM_PERMISSAO = "scope_not_authorized"
CODIGO_LIMITE_MINUTO = "rate_limit_exceeded"
# Recusa definitiva do publish_id na consulta (R9-3). Endpoint não conferido: ver o README.
CODIGOS_ID_RECUSADO = frozenset(
    {"invalid_publish_id", "token_not_authorized_for_specified_publish_id", "invalid_param"}
)
STATUS_ID_RECUSADO = frozenset({400, 404})
AVISO_ID_RECUSADO = (
    "o envio anterior ao TikTok não foi confirmado (a rede não reconhece essa publicação) e nada "
    "foi reenviado. Confira no TikTok antes de tentar de novo: repetir envia o vídeo outra vez"
)


class PublishIdDesconhecidoError(PublisherRejectedError):
    """O TikTok recusou o publish_id: não dá para saber se o envio anterior virou vídeo."""


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=UTF-8"}


def _json(dados: bytes) -> dict[str, Any]:
    try:
        valor: object = json.loads(dados)
    except ValueError as erro:
        raise TemporaryJobError("resposta inesperada do TikTok (não é JSON)") from erro
    if not isinstance(valor, dict):
        raise TemporaryJobError("resposta inesperada do TikTok")
    return valor


def _codigo(dados: bytes) -> str:
    try:
        corpo = json.loads(dados)
    except ValueError:
        return ""
    erro = corpo.get("error") if isinstance(corpo, dict) else None
    codigo = erro.get("code") if isinstance(erro, dict) else None
    return codigo if isinstance(codigo, str) else ""


def _erro(status: int, dados: bytes) -> Exception:
    """Mapeia o erro do TikTok para as falhas da fila (RN-06). Sem o corpo da mensagem."""
    codigo = _codigo(dados)
    if codigo == CODIGO_NAO_AUDITADO:
        return PublisherRejectedError(
            "o app ainda não passou na auditoria do TikTok: só publica em privado até a auditoria"
        )
    if codigo in CODIGOS_LIMITE_DIARIO:
        return QuotaExceededError("limite diário de publicação do TikTok atingido", None)
    if codigo == CODIGO_SEM_PERMISSAO:
        return PublisherRejectedError(
            "a conta do TikTok não tem a permissão de publicação: conecte de novo"
        )
    if codigo == CODIGO_TOKEN_INVALIDO or status == 401:
        return TokenRecusadoError(
            f"token do TikTok recusado (HTTP {status}): o app precisa renovar o acesso"
        )
    if codigo == CODIGO_LIMITE_MINUTO or status == 429:
        return TemporaryJobError("limite por minuto do TikTok: nova tentativa")
    if status >= 500 or status == 408:
        return TemporaryJobError(f"TikTok indisponível (HTTP {status})")
    return PublisherRejectedError(
        f"TikTok recusou o pedido (HTTP {status}, código {codigo or 'sem código'})"
    )


def _privacidade(valor: str) -> str:
    if valor not in PRIVACIDADE:
        raise PublisherRejectedError("o TikTok não tem a visibilidade pedida (não listada)")
    return PRIVACIDADE[valor]


def _legenda_utf16(texto: str) -> int:
    return len(texto.encode("utf-16-le")) // 2


class TikTokPublisher:
    network = "tiktok"

    def __init__(
        self,
        transporte: Transporte | None = None,
        chunk_bytes: int = CHUNK_BYTES,
        espera: Callable[[float], None] = time.sleep,
    ) -> None:
        self._transporte: Transporte = transporte or transporte_urllib
        self._chunk_bytes = chunk_bytes
        self._espera = espera

    def upload(
        self,
        token: str,
        pedido: PedidoPublicacao,
        arquivo: Path,
        retomada: Retomada | None = None,
    ) -> ResultadoEnvio:
        retomada = retomada or Retomada()
        # RN-11: envio já completo na rede: só acompanha o estado, sem init nem envio de novo.
        if retomada.video_id is not None:
            return self._aguarda_publicacao(token, retomada.video_id, retomada)
        # `sessao_anterior`: deixada pela troca de etapas ou por uma publicação cancelada (R9-2).
        guardada = retomada.sessao or retomada.sessao_anterior
        if guardada is not None and guardada.startswith(ULTIMA_PARTE_ENVIADA):
            anterior = guardada.removeprefix(ULTIMA_PARTE_ENVIADA)
            # O derivado pode ter sido refeito: vale o tamanho do arquivo daquele envio.
            tamanho_enviado = retomada.tamanho_sessao or arquivo.stat().st_size
            resultado = self._retoma(token, anterior, tamanho_enviado, retomada)
            if resultado is not None:
                return resultado
        privacidade = _privacidade(pedido.privacidade)
        if _legenda_utf16(pedido.descricao) > LEGENDA_MAXIMA_UTF16:
            raise PublisherRejectedError(
                f"legenda do TikTok com mais de {LEGENDA_MAXIMA_UTF16} unidades UTF-16"
            )
        tamanho = arquivo.stat().st_size
        if tamanho == 0:
            raise PublisherRejectedError("arquivo de vídeo vazio")
        partes, tamanho_parte = self._plano(tamanho)
        publish_id, upload_url = self._inicia(
            token, pedido, privacidade, tamanho, tamanho_parte, partes
        )
        retomada.ao_criar_sessao(publish_id)
        self._envia_partes(
            upload_url,
            arquivo,
            tamanho,
            tamanho_parte,
            partes,
            lambda: retomada.ao_criar_sessao(f"{ULTIMA_PARTE_ENVIADA}{publish_id}"),
        )
        # Envio completo: a partir daqui o ID é guardado e uma retentativa não reenvia (RN-11).
        retomada.ao_receber_video(publish_id)
        return self._aguarda_publicacao(token, publish_id, retomada)

    def schedule(
        self,
        token: str,
        pedido: PedidoPublicacao,
        arquivo: Path,
        publicar_em: datetime,
        retomada: Retomada | None = None,
    ) -> ResultadoEnvio:
        raise NotImplementedError(
            "o TikTok não tem agendamento nativo (RN-07): o despacho publica no horário"
        )

    def status(self, token: str, external_id: str) -> EstadoPublicacao:
        estado, _motivo, _enviados = self._consulta(token, external_id)
        return EstadoPublicacao(existe=True, processamento=estado)

    def _plano(self, tamanho: int) -> tuple[int, int]:
        """Devolve (partes, tamanho da parte). A última parte absorve o resto (doc)."""
        partes = max(1, tamanho // self._chunk_bytes)
        tamanho_parte = tamanho if partes == 1 else self._chunk_bytes
        return partes, tamanho_parte

    def _inicia(
        self,
        token: str,
        pedido: PedidoPublicacao,
        privacidade: str,
        tamanho: int,
        tamanho_parte: int,
        partes: int,
    ) -> tuple[str, str]:
        corpo = json.dumps(
            {
                "post_info": {"title": pedido.descricao, "privacy_level": privacidade},
                "source_info": {
                    "source": "FILE_UPLOAD",
                    "video_size": tamanho,
                    "chunk_size": tamanho_parte,
                    "total_chunk_count": partes,
                },
            }
        ).encode("utf-8")
        status, _cab, dados = self._transporte(
            "POST", INIT_URL, _bearer(token), corpo, TIMEOUT_SECONDS
        )
        if status != 200 or _codigo(dados) not in ("", "ok"):
            raise _erro(status, dados)
        dados_init = _json(dados).get("data")
        if not isinstance(dados_init, dict):
            raise TemporaryJobError("o TikTok não devolveu os dados do envio")
        publish_id = dados_init.get("publish_id")
        upload_url = dados_init.get("upload_url")
        if not isinstance(publish_id, str) or not isinstance(upload_url, str):
            raise TemporaryJobError("o TikTok não devolveu o ID da publicação ou a URL de envio")
        return publish_id, upload_url

    def _envia_partes(
        self,
        upload_url: str,
        arquivo: Path,
        tamanho: int,
        tamanho_parte: int,
        partes: int,
        antes_da_ultima: Callable[[], None],
    ) -> None:
        with arquivo.open("rb") as origem:
            for indice in range(partes):
                inicio = indice * tamanho_parte
                ultima = indice == partes - 1
                fim = tamanho - 1 if ultima else inicio + tamanho_parte - 1
                bloco = origem.read(fim - inicio + 1)
                if len(bloco) != fim - inicio + 1:
                    raise PublisherRejectedError("o arquivo de vídeo mudou de tamanho no envio")
                cabecalhos = {
                    "Content-Type": MIME_VIDEO,
                    "Content-Length": str(len(bloco)),
                    "Content-Range": f"bytes {inicio}-{fim}/{tamanho}",
                }
                if ultima:
                    antes_da_ultima()
                status, _cab, dados = self._transporte(
                    "PUT", upload_url, cabecalhos, bloco, TIMEOUT_SECONDS
                )
                esperado = 201 if ultima else 206
                if status == esperado:
                    continue
                if status >= 400:
                    raise _erro(status, dados)
                raise TemporaryJobError(f"resposta inesperada do TikTok no envio (HTTP {status})")

    def _consulta(self, token: str, publish_id: str) -> tuple[str, str | None, int | None]:
        if len(publish_id) > 64:
            raise ValueError("publish_id do TikTok com mais de 64 caracteres")
        corpo = json.dumps({"publish_id": publish_id}).encode("utf-8")
        status, _cab, dados = self._transporte(
            "POST", STATUS_URL, _bearer(token), corpo, TIMEOUT_SECONDS
        )
        codigo = _codigo(dados)
        if status != 200 or codigo not in ("", "ok"):
            erro = _erro(status, dados)
            if isinstance(erro, PublisherRejectedError) and (
                codigo in CODIGOS_ID_RECUSADO or status in STATUS_ID_RECUSADO
            ):
                raise PublishIdDesconhecidoError(AVISO_ID_RECUSADO)
            raise erro
        bloco = _json(dados).get("data")
        if not isinstance(bloco, dict) or not isinstance(bloco.get("status"), str):
            raise TemporaryJobError("o TikTok não devolveu o estado da publicação")
        motivo = bloco.get("fail_reason")
        enviados = bloco.get("uploaded_bytes")
        return (
            str(bloco["status"]),
            motivo if isinstance(motivo, str) else None,
            enviados if isinstance(enviados, int) else None,
        )

    def _retoma(
        self, token: str, publish_id: str, tamanho: int, retomada: Retomada
    ) -> ResultadoEnvio | None:
        """Envio anterior que pode ter completado. `None`: não completou, pode fazer init novo."""
        estado, _motivo, enviados = self._consulta(token, publish_id)
        if estado == ESTADO_PUBLICADO:
            return ResultadoEnvio(publish_id)
        if estado == ESTADO_FALHOU or (enviados is not None and enviados < tamanho):
            return None
        return self._aguarda_publicacao(token, publish_id, retomada)

    def _aguarda_publicacao(
        self, token: str, publish_id: str, retomada: Retomada
    ) -> ResultadoEnvio:
        for _ in range(TENTATIVAS_ESTADO):
            estado, motivo, _enviados = self._consulta(token, publish_id)
            if estado == ESTADO_PUBLICADO:
                return ResultadoEnvio(publish_id)
            if estado == ESTADO_FALHOU:
                # O envio recusado não pode ser retomado: sem apagar o ID, toda nova tentativa
                # só consultaria este mesmo estado `FAILED` e nunca reenviaria o vídeo.
                retomada.ao_descartar_video()
                detalhe = f": {motivo[:80]}" if motivo else ""
                raise PublisherRejectedError(f"o TikTok não publicou o vídeo{detalhe}")
            self._espera(INTERVALO_ESTADO_S)
        raise TemporaryJobError("o TikTok ainda processa o vídeo: nova tentativa")

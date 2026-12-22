"""Adaptador do Instagram Reels (Content Publishing API): contêiner, upload por arquivo local,
publicação e estado (RF-09, RN-11). Só API oficial (RN-12).

Protocolo (`docs/INTEGRACOES.md`, seção Instagram):
1. IG User ID: `/me/accounts?fields=instagram_business_account`, resolvido pelo token e guardado
   em memória por token (decisão de F3-2-T01). O registro da conta não muda.
2. Contêiner: POST `/{IG_ID}/media?upload_type=resumable` com `media_type=REELS` e a legenda. O ID
   do contêiner é guardado antes do envio dos bytes, para retomar sem criar outro (RF-27).
3. Bytes: POST em `rupload.facebook.com` com `Authorization: OAuth`, `offset` e `file_size`.
4. Processamento: GET `/{contêiner}?fields=status_code` até `FINISHED`.
5. Publicação: POST `/{IG_ID}/media_publish` com `creation_id`. O ID da mídia é guardado (RN-11).
6. Teto: GET `/{IG_ID}/content_publishing_limit` antes de criar o contêiner.

Sem agendamento nativo no Instagram (RN-07): o despacho publica no horário, então `schedule`
não se aplica a esta rede. A API não tem campo de título para Reels (só a legenda, `descricao`),
e a privacidade do pedido também não é enviada (a INTEGRACOES.md não registra campo para Reels).

Pontos sem fonte confirmada nesta sessão (a doc não pôde ser lida; ver
`tests/contract/instagram/README.md`): `media_type=REELS` no contêiner, `config.quota_total` na
consulta de teto, os códigos de limitação da Graph API e o envio em partes com `offset`.
"""

from __future__ import annotations

import hashlib
import json
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from youchannel_engine.jobs.errors import QuotaExceededError, TemporaryJobError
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

GRAPH_URL = "https://graph.facebook.com/v27.0"
RUPLOAD_URL = "https://rupload.facebook.com/ig-api-upload/v27.0"
MEDIA_TYPE = "REELS"
LEGENDA_MAXIMA = 2200  # caracteres, INTEGRACOES.md (EF-Q06)
TETO_PADRAO = 50  # usado quando a consulta de teto falha (decisão de F3-2-T01)
CHUNK_BYTES = 8 * 1024 * 1024
TIMEOUT_SECONDS = 120.0
TENTATIVAS_PROCESSAMENTO = 30
INTERVALO_PROCESSAMENTO_S = 10.0
FINISHED = "FINISHED"
PUBLISHED = "PUBLISHED"
ESTADOS_CONTEINER_PERDIDO = frozenset({"ERROR", "EXPIRED"})
CODIGO_OBJETO_INEXISTENTE = 100
# Códigos de limitação de uso da Graph API. Não conferidos na doc nesta sessão.
CODIGOS_LIMITE = frozenset({4, 17, 32, 613})
CODIGO_TOKEN_INVALIDO = 190


class TokenRevogadoError(TemporaryJobError):
    """Token recusado com o código 190: a Meta não tem renovação no app (FL-01, R15-04).

    A publicação e a coleta de comentários tratam como definitivo e marcam a conta
    `requer_acao`. É subclasse de `TemporaryJobError` para os demais usos do adaptador não mudarem.
    """


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _json(dados: bytes) -> dict[str, Any]:
    try:
        valor: object = json.loads(dados)
    except ValueError as erro:
        raise TemporaryJobError("resposta inesperada do Instagram (não é JSON)") from erro
    if not isinstance(valor, dict):
        raise TemporaryJobError("resposta inesperada do Instagram")
    return valor


def _erro_graph(dados: bytes) -> dict[str, Any]:
    try:
        corpo = json.loads(dados)
    except ValueError:
        return {}
    erro = corpo.get("error") if isinstance(corpo, dict) else None
    return erro if isinstance(erro, dict) else {}


def _codigo(dados: bytes) -> object:
    return _erro_graph(dados).get("code")


def _erro(status: int, dados: bytes) -> Exception:
    """Mapeia a resposta de erro para as falhas da fila (RN-06). Sem o corpo da mensagem."""
    erro = _erro_graph(dados)
    codigo = erro.get("code")
    if codigo == CODIGO_TOKEN_INVALIDO:
        return TokenRevogadoError(
            f"token do Instagram revogado ou expirado (HTTP {status}): conecte a conta de novo"
        )
    if status == 401:
        return TemporaryJobError(f"token do Instagram recusado (HTTP {status}): nova tentativa")
    if status == 429 or codigo in CODIGOS_LIMITE:
        return QuotaExceededError("limite de uso do Instagram atingido", None)
    if erro.get("is_transient") is True or status >= 500 or status == 408:
        return TemporaryJobError(f"Instagram indisponível (HTTP {status}, código {codigo})")
    return PublisherRejectedError(f"Instagram recusou o pedido (HTTP {status}, código {codigo})")


class InstagramPublisher:
    network = "instagram"

    def __init__(
        self,
        transporte: Transporte | None = None,
        chunk_bytes: int = CHUNK_BYTES,
        espera: Callable[[float], None] = time.sleep,
    ) -> None:
        self._transporte: Transporte = transporte or transporte_urllib
        self._chunk_bytes = chunk_bytes
        self._espera = espera
        # IG User ID por hash do token: o token em si não fica guardado (RN-08).
        self._ig_ids: dict[str, str] = {}

    def upload(
        self,
        token: str,
        pedido: PedidoPublicacao,
        arquivo: Path,
        retomada: Retomada | None = None,
    ) -> ResultadoEnvio:
        retomada = retomada or Retomada()
        # RN-11: publicação já confirmada pela rede nunca é enviada de novo.
        if retomada.video_id is not None:
            return ResultadoEnvio(retomada.video_id)
        if len(pedido.descricao) > LEGENDA_MAXIMA:
            raise PublisherRejectedError(
                f"legenda do Instagram com mais de {LEGENDA_MAXIMA} caracteres"
            )
        tamanho = arquivo.stat().st_size
        if tamanho == 0:
            raise PublisherRejectedError("arquivo de vídeo vazio")
        ig_id = self.ig_user_id(token)
        try:
            self._confere_teto(token, ig_id)
        except QuotaExceededError:
            # Um Reel que já saiu não espera quota: confere o contêiner guardado (RN-11).
            guardado = retomada.sessao or retomada.sessao_anterior
            if guardado is None or self._estado_conteiner(token, guardado) != PUBLISHED:
                raise
            conteiner, publicado = guardado, True
        else:
            conteiner, publicado = self._prepara_conteiner(
                token, ig_id, pedido, arquivo, tamanho, retomada
            )
        # Contêiner já PUBLISHED: a mídia existe (publicação anterior sem o ID gravado).
        media = (
            self._midia_do_conteiner(token, conteiner)
            if publicado
            else self._publica(token, ig_id, conteiner)
        )
        retomada.ao_receber_video(media)
        return ResultadoEnvio(media)

    def schedule(
        self,
        token: str,
        pedido: PedidoPublicacao,
        arquivo: Path,
        publicar_em: datetime,
        retomada: Retomada | None = None,
    ) -> ResultadoEnvio:
        raise NotImplementedError(
            "o Instagram não tem agendamento nativo (RN-07): o despacho publica no horário"
        )

    def status(self, token: str, external_id: str) -> EstadoPublicacao:
        if not external_id.isdigit():
            raise ValueError("ID de mídia do Instagram inválido")
        status, _cab, dados = self._transporte(
            "GET", f"{GRAPH_URL}/{external_id}?fields=id", _bearer(token), b"", TIMEOUT_SECONDS
        )
        if status == 200:
            return EstadoPublicacao(existe=True)
        if status == 404 or _codigo(dados) == CODIGO_OBJETO_INEXISTENTE:
            return EstadoPublicacao(existe=False)
        raise _erro(status, dados)

    def ig_user_id(self, token: str) -> str:
        """IG User ID da conta profissional do token; usado também pela coleta (RF-32)."""
        chave = hashlib.sha256(token.encode("utf-8")).hexdigest()
        if chave in self._ig_ids:
            return self._ig_ids[chave]
        status, _cab, dados = self._transporte(
            "GET",
            f"{GRAPH_URL}/me/accounts?fields=instagram_business_account",
            _bearer(token),
            b"",
            TIMEOUT_SECONDS,
        )
        if status != 200:
            raise _erro(status, dados)
        for pagina in _json(dados).get("data", []):
            conta = pagina.get("instagram_business_account") if isinstance(pagina, dict) else None
            if isinstance(conta, dict) and isinstance(conta.get("id"), str):
                ig_id: str = conta["id"]
                self._ig_ids[chave] = ig_id
                return ig_id
        raise PublisherRejectedError(
            "nenhuma conta profissional do Instagram vinculada às páginas desta conexão"
        )

    def _confere_teto(self, token: str, ig_id: str) -> None:
        """RN-06: publicação além do teto da janela de 24 h vai a `aguardando_quota`.

        Se a consulta falhar, o uso fica desconhecido e o envio segue; a rede recusa o excesso
        e o erro cai em `_erro`. Com a consulta falhando, o teto de 50 não bloqueia nada.
        """
        status, _cab, dados = self._transporte(
            "GET",
            f"{GRAPH_URL}/{ig_id}/content_publishing_limit?fields=config,quota_usage",
            _bearer(token),
            b"",
            TIMEOUT_SECONDS,
        )
        if status != 200:
            return
        try:
            itens = _json(dados).get("data", [])
        except TemporaryJobError:
            return
        if not itens or not isinstance(itens[0], dict):
            return
        uso = itens[0].get("quota_usage")
        config = itens[0].get("config")
        total = config.get("quota_total") if isinstance(config, dict) else None
        teto = total if isinstance(total, int) else TETO_PADRAO
        if isinstance(uso, int) and uso >= teto:
            raise QuotaExceededError(
                "limite de publicações do Instagram nas últimas 24 h atingido", None
            )

    def _prepara_conteiner(
        self,
        token: str,
        ig_id: str,
        pedido: PedidoPublicacao,
        arquivo: Path,
        tamanho: int,
        retomada: Retomada,
    ) -> tuple[str, bool]:
        """RF-27: retoma o contêiner guardado quando a rede ainda o aceita.

        Devolve o contêiner e se ele já está publicado (nada a enviar nem a publicar).
        """
        conteiner: str | None = None
        # Contêiner de antes de trocar etapas ou cancelar (R8-2): leva o vídeo antigo, então só
        # vale se a rede já o publicou.
        anterior = retomada.sessao_anterior
        if retomada.sessao is None and anterior is not None:
            if self._estado_conteiner(token, anterior) == PUBLISHED:
                return anterior, True
        if retomada.sessao is not None:
            estado = self._estado_conteiner(token, retomada.sessao)
            if estado == PUBLISHED:
                return retomada.sessao, True
            if estado == FINISHED:
                return retomada.sessao, False
            if estado not in ESTADOS_CONTEINER_PERDIDO:
                conteiner = retomada.sessao  # em andamento: os bytes são enviados de novo
        if conteiner is None:
            conteiner = self._cria_conteiner(token, ig_id, pedido)
            retomada.ao_criar_sessao(conteiner)
        self._envia_bytes(token, conteiner, arquivo, tamanho)
        self._espera_processamento(token, conteiner)
        return conteiner, False

    def _cria_conteiner(self, token: str, ig_id: str, pedido: PedidoPublicacao) -> str:
        corpo = urlencode({"media_type": MEDIA_TYPE, "caption": pedido.descricao}).encode("utf-8")
        cabecalhos = {
            **_bearer(token),
            "Content-Type": "application/x-www-form-urlencoded",
        }
        status, _cab, dados = self._transporte(
            "POST",
            f"{GRAPH_URL}/{ig_id}/media?upload_type=resumable",
            cabecalhos,
            corpo,
            TIMEOUT_SECONDS,
        )
        if status != 200:
            raise _erro(status, dados)
        conteiner = _json(dados).get("id")
        if not isinstance(conteiner, str) or not conteiner:
            raise TemporaryJobError("o Instagram não devolveu o ID do contêiner")
        return conteiner

    def _envia_bytes(self, token: str, conteiner: str, arquivo: Path, tamanho: int) -> None:
        with arquivo.open("rb") as origem:
            enviado = 0
            while enviado < tamanho:
                bloco = origem.read(min(self._chunk_bytes, tamanho - enviado))
                if not bloco:
                    raise PublisherRejectedError("o arquivo de vídeo mudou de tamanho no envio")
                cabecalhos = {
                    "Authorization": f"OAuth {token}",
                    "offset": str(enviado),
                    "file_size": str(tamanho),
                    "Content-Type": "application/octet-stream",
                    "Content-Length": str(len(bloco)),
                }
                status, _cab, dados = self._transporte(
                    "POST", f"{RUPLOAD_URL}/{conteiner}", cabecalhos, bloco, TIMEOUT_SECONDS
                )
                if status != 200:
                    raise _erro(status, dados)
                enviado += len(bloco)

    def _espera_processamento(self, token: str, conteiner: str) -> None:
        for _ in range(TENTATIVAS_PROCESSAMENTO):
            estado = self._estado_conteiner(token, conteiner)
            if estado == FINISHED:
                return
            if estado in ESTADOS_CONTEINER_PERDIDO:
                raise PublisherRejectedError(
                    f"o Instagram não processou o vídeo (contêiner {estado})"
                )
            self._espera(INTERVALO_PROCESSAMENTO_S)
        raise TemporaryJobError("o Instagram ainda processa o vídeo: nova tentativa")

    def _estado_conteiner(self, token: str, conteiner: str) -> str:
        if not conteiner.isdigit():
            return "EXPIRED"  # ID que a rede não reconhece não serve mais
        status, _cab, dados = self._transporte(
            "GET",
            f"{GRAPH_URL}/{conteiner}?fields=status_code",
            _bearer(token),
            b"",
            TIMEOUT_SECONDS,
        )
        if status == 200:
            return str(_json(dados).get("status_code", ""))
        if status == 404 or _codigo(dados) == CODIGO_OBJETO_INEXISTENTE:
            return "EXPIRED"
        raise _erro(status, dados)

    def _midia_do_conteiner(self, token: str, conteiner: str) -> str:
        status, _cab, dados = self._transporte(
            "GET", f"{GRAPH_URL}/{conteiner}?fields=id", _bearer(token), b"", TIMEOUT_SECONDS
        )
        if status != 200:
            raise _erro(status, dados)
        media = _json(dados).get("id")
        if not isinstance(media, str) or not media:
            raise TemporaryJobError("o Instagram não devolveu o ID da mídia do contêiner")
        return media

    def _publica(self, token: str, ig_id: str, conteiner: str) -> str:
        corpo = urlencode({"creation_id": conteiner}).encode("utf-8")
        cabecalhos = {
            **_bearer(token),
            "Content-Type": "application/x-www-form-urlencoded",
        }
        status, _cab, dados = self._transporte(
            "POST", f"{GRAPH_URL}/{ig_id}/media_publish", cabecalhos, corpo, TIMEOUT_SECONDS
        )
        if status != 200:
            raise _erro(status, dados)
        media = _json(dados).get("id")
        if not isinstance(media, str) or not media:
            raise TemporaryJobError("o Instagram não devolveu o ID da publicação")
        return media

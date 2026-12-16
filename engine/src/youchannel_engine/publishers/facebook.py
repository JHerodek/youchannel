"""Adaptador do Facebook (Página): upload em sessão, publicação e agendamento nativo (RF-23, RN-12).

O adaptador recebe o token de USUÁRIO da conexão (decisão de F5-T03). O token de Página é obtido
a cada envio por `GET /me/accounts` e não é guardado (RN-08). Protocolo (`docs/INTEGRACOES.md`,
seção Facebook):
1. Página: `GET /me/accounts?fields=id,access_token`, com o token de usuário. Usa a primeira Página.
2. Sessão: `POST /{APP_ID}/uploads` com `file_name`, `file_length` e `file_type`, com o token de
   usuário (a doc pede token de usuário nesse passo). O `file_name` é genérico, sem nome local.
3. Bytes: `POST /{sessão}` com `Authorization: OAuth <token de usuário>`, `file_offset` e o bloco.
   A resposta do último bloco traz o identificador `h`.
4. Publicação: `POST` em `graph-video.facebook.com/{PAGE_ID}/videos` com o token de Página,
   `fbuploader_video_file_chunk=h`, `title` e `description`. Agendamento: `published=false` e
   `scheduled_publish_time` (entre 10 min e 6 meses à frente; RN-07, agendamento nativo).

Sem retomada parcial do envio: cada tentativa abre uma sessão nova. Isso não duplica o vídeo, porque
o ID recebido é guardado (RN-11) e a publicação confirmada não é enviada de novo.

Pontos sem fonte confirmada nesta sessão (ver `tests/contract/facebook/README.md`): o nome do campo
`id` na resposta de `/uploads`, o campo `h`, o uso de `Bearer` na publicação (a doc mostra o
parâmetro `access_token`), a combinação `published=false` com `scheduled_publish_time`, a
consulta de existência, os códigos de limite e a janela de 6 meses (tomada como 180 dias).
"""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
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
GRAPH_VIDEO_URL = "https://graph-video.facebook.com/v27.0"
TIPO_ARQUIVO = "video/mp4"
NOME_NEUTRO = "video.mp4"
CHUNK_BYTES = 8 * 1024 * 1024
TIMEOUT_SECONDS = 120.0
JANELA_MINIMA = timedelta(minutes=10)
JANELA_MAXIMA = timedelta(days=180)
CODIGO_TOKEN_INVALIDO = 190
CODIGO_OBJETO_INEXISTENTE = 100
# Códigos de limite de uso da Graph API. Não conferidos na doc nesta sessão.
CODIGOS_LIMITE = frozenset({4, 17, 32, 613})


def _agora_utc() -> datetime:
    return datetime.now(UTC)


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _json(dados: bytes) -> dict[str, Any]:
    try:
        valor: object = json.loads(dados)
    except ValueError as erro:
        raise TemporaryJobError("resposta inesperada do Facebook (não é JSON)") from erro
    if not isinstance(valor, dict):
        raise TemporaryJobError("resposta inesperada do Facebook")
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
    """Mapeia a resposta de erro para as falhas da fila (RN-06). Sem a mensagem da rede."""
    erro = _erro_graph(dados)
    codigo = erro.get("code")
    if status == 401 or codigo == CODIGO_TOKEN_INVALIDO:
        return TemporaryJobError(
            f"token do Facebook recusado (HTTP {status}): o main renova e tenta de novo"
        )
    if status == 429 or codigo in CODIGOS_LIMITE:
        return QuotaExceededError("limite de uso do Facebook atingido", None)
    if status >= 500 or status == 408:
        return TemporaryJobError(f"Facebook indisponível (HTTP {status}, código {codigo})")
    return PublisherRejectedError(f"Facebook recusou o pedido (HTTP {status}, código {codigo})")


class FacebookPublisher:
    network = "facebook"

    def __init__(
        self,
        app_id: str,
        transporte: Transporte | None = None,
        chunk_bytes: int = CHUNK_BYTES,
        agora: Callable[[], datetime] = _agora_utc,
    ) -> None:
        if not app_id:
            raise ValueError("o adaptador do Facebook precisa do ID do app")
        self._app_id = app_id
        self._transporte: Transporte = transporte or transporte_urllib
        self._chunk_bytes = chunk_bytes
        self._agora = agora

    def upload(
        self,
        token: str,
        pedido: PedidoPublicacao,
        arquivo: Path,
        retomada: Retomada | None = None,
    ) -> ResultadoEnvio:
        return self._envia(token, pedido, arquivo, retomada, agendado_para=None)

    def schedule(
        self,
        token: str,
        pedido: PedidoPublicacao,
        arquivo: Path,
        publicar_em: datetime,
        retomada: Retomada | None = None,
    ) -> ResultadoEnvio:
        self._confere_janela(publicar_em)
        return self._envia(token, pedido, arquivo, retomada, agendado_para=publicar_em)

    def status(self, token: str, external_id: str) -> EstadoPublicacao:
        if not external_id.isdigit():
            raise ValueError("ID de vídeo do Facebook inválido")
        pagina_id, token_pagina = self._pagina(token)
        del pagina_id
        status, _cab, dados = self._transporte(
            "GET",
            f"{GRAPH_URL}/{external_id}?fields=id",
            _bearer(token_pagina),
            b"",
            TIMEOUT_SECONDS,
        )
        if status == 200:
            return EstadoPublicacao(existe=True)
        if status == 404 or _codigo(dados) == CODIGO_OBJETO_INEXISTENTE:
            return EstadoPublicacao(existe=False)
        raise _erro(status, dados)

    def _envia(
        self,
        token: str,
        pedido: PedidoPublicacao,
        arquivo: Path,
        retomada: Retomada | None,
        agendado_para: datetime | None,
    ) -> ResultadoEnvio:
        retomada = retomada or Retomada()
        # RN-11: vídeo já confirmado pela rede nunca é enviado de novo.
        if retomada.video_id is not None:
            return ResultadoEnvio(retomada.video_id)
        tamanho = arquivo.stat().st_size
        if tamanho == 0:
            raise PublisherRejectedError("arquivo de vídeo vazio")
        pagina_id, token_pagina = self._pagina(token)
        handle = self._envia_bytes(token, arquivo, tamanho, retomada)
        video = self._publica(token_pagina, pagina_id, pedido, handle, agendado_para)
        retomada.ao_receber_video(video)
        return ResultadoEnvio(video)

    def _pagina(self, token_usuario: str) -> tuple[str, str]:
        """Primeira Página da conexão e o token dela. O token não é guardado (RN-08)."""
        status, _cab, dados = self._transporte(
            "GET",
            f"{GRAPH_URL}/me/accounts?fields=id,access_token",
            _bearer(token_usuario),
            b"",
            TIMEOUT_SECONDS,
        )
        if status != 200:
            raise _erro(status, dados)
        for pagina in _json(dados).get("data", []):
            if not isinstance(pagina, dict):
                continue
            pagina_id = pagina.get("id")
            token_pagina = pagina.get("access_token")
            if isinstance(pagina_id, str) and isinstance(token_pagina, str):
                return pagina_id, token_pagina
        raise PublisherRejectedError("nenhuma Página do Facebook gerenciada por esta conexão")

    def _envia_bytes(
        self, token_usuario: str, arquivo: Path, tamanho: int, retomada: Retomada
    ) -> str:
        sessao = self._abre_sessao(token_usuario, tamanho)
        retomada.ao_criar_sessao(sessao)
        ultima: bytes = b""
        with arquivo.open("rb") as origem:
            enviado = 0
            while enviado < tamanho:
                bloco = origem.read(min(self._chunk_bytes, tamanho - enviado))
                if not bloco:
                    raise PublisherRejectedError("o arquivo de vídeo mudou de tamanho no envio")
                cabecalhos = {
                    "Authorization": f"OAuth {token_usuario}",
                    "file_offset": str(enviado),
                    "Content-Type": "application/octet-stream",
                    "Content-Length": str(len(bloco)),
                }
                status, _cab, dados = self._transporte(
                    "POST", f"{GRAPH_URL}/{sessao}", cabecalhos, bloco, TIMEOUT_SECONDS
                )
                if status != 200:
                    raise _erro(status, dados)
                enviado += len(bloco)
                ultima = dados
        handle = _json(ultima).get("h")
        if not isinstance(handle, str) or not handle:
            raise TemporaryJobError("o Facebook não devolveu o identificador do arquivo")
        return handle

    def _abre_sessao(self, token_usuario: str, tamanho: int) -> str:
        corpo = urlencode(
            {"file_name": NOME_NEUTRO, "file_length": str(tamanho), "file_type": TIPO_ARQUIVO}
        ).encode("utf-8")
        cabecalhos = {
            **_bearer(token_usuario),
            "Content-Type": "application/x-www-form-urlencoded",
        }
        status, _cab, dados = self._transporte(
            "POST", f"{GRAPH_URL}/{self._app_id}/uploads", cabecalhos, corpo, TIMEOUT_SECONDS
        )
        if status != 200:
            raise _erro(status, dados)
        sessao = _json(dados).get("id")
        if not isinstance(sessao, str) or not sessao:
            raise TemporaryJobError("o Facebook não devolveu a sessão de upload")
        return sessao

    def _publica(
        self,
        token_pagina: str,
        pagina_id: str,
        pedido: PedidoPublicacao,
        handle: str,
        agendado_para: datetime | None,
    ) -> str:
        campos: dict[str, str] = {
            "title": pedido.titulo,
            "description": pedido.descricao,
            "fbuploader_video_file_chunk": handle,
        }
        if agendado_para is not None:
            campos["published"] = "false"
            campos["scheduled_publish_time"] = str(int(agendado_para.timestamp()))
        cabecalhos = {
            **_bearer(token_pagina),
            "Content-Type": "application/x-www-form-urlencoded",
        }
        status, _cab, dados = self._transporte(
            "POST",
            f"{GRAPH_VIDEO_URL}/{pagina_id}/videos",
            cabecalhos,
            urlencode(campos).encode("utf-8"),
            TIMEOUT_SECONDS,
        )
        if status != 200:
            raise _erro(status, dados)
        video = _json(dados).get("id")
        if not isinstance(video, str) or not video:
            raise TemporaryJobError("o Facebook não devolveu o ID do vídeo")
        return video

    def _confere_janela(self, publicar_em: datetime) -> None:
        """Agendamento nativo: entre 10 min e 6 meses à frente (EF-Q15, doc da Página)."""
        if publicar_em.tzinfo is None:
            raise ValueError("horário de agendamento do Facebook sem fuso")
        distancia = publicar_em - self._agora()
        if distancia < JANELA_MINIMA or distancia > JANELA_MAXIMA:
            raise PublisherRejectedError(
                "horário fora da janela de agendamento do Facebook (de 10 min a 6 meses)"
            )

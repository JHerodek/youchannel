"""Leitura de comentários do YouTube (RF-32, EF-Q35): `commentThreads.list`, 1 unidade por página.

A resposta traz dados do autor (nome, ID de canal, foto, link). Eles são ignorados aqui: o
modelo não tem onde guardá-los (RN-18). Quota esgotada vira `QuotaExceededError` (RN-20).
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlencode

from youchannel_engine.jobs.errors import QuotaExceededError, TemporaryJobError
from youchannel_engine.publishers.youtube import MOTIVOS_QUOTA, transporte_urllib

URL_COMENTARIOS = "https://www.googleapis.com/youtube/v3/commentThreads"
TAMANHO_DA_PAGINA = 100
TIMEOUT_SECONDS = 30.0

Resposta = tuple[int, Mapping[str, str], bytes]
Transporte = Callable[[str, str, dict[str, str], bytes, float], Resposta]


class ErroDeComentarios(Exception):
    """A rede recusou a leitura (ex.: comentários desligados). Não é quota nem falha de rede."""


@dataclass(frozen=True, slots=True)
class ComentarioColetado:
    id_externo: str
    id_video_externo: str
    id_pai: str | None
    texto: str
    publicado_em: datetime
    curtidas: int


@dataclass(frozen=True, slots=True)
class ConversaColetada:
    """Um comentário de topo com as respostas que vieram junto (até 5 pela API)."""

    comentario: ComentarioColetado
    respostas: tuple[ComentarioColetado, ...]


@dataclass(frozen=True, slots=True)
class PaginaDeComentarios:
    conversas: tuple[ConversaColetada, ...]
    proxima: str | None


def _instante(texto: str) -> datetime:
    return datetime.fromisoformat(texto.replace("Z", "+00:00")).astimezone(UTC)


def _do_comentario(bruto: dict[str, Any], video_id: str) -> ComentarioColetado:
    # Campos author* não são lidos de propósito (RN-18).
    dados: dict[str, Any] = bruto["snippet"]
    return ComentarioColetado(
        id_externo=str(bruto["id"]),
        id_video_externo=str(dados.get("videoId") or video_id),
        id_pai=dados.get("parentId") or None,
        texto=str(dados.get("textOriginal", "")),
        publicado_em=_instante(str(dados["publishedAt"])),
        curtidas=int(dados.get("likeCount", 0)),
    )


def interpreta_pagina(corpo: dict[str, Any]) -> PaginaDeComentarios:
    conversas: list[ConversaColetada] = []
    for item in corpo.get("items", []):
        snippet: dict[str, Any] = item["snippet"]
        video_id = str(snippet.get("videoId", ""))
        topo = _do_comentario(snippet["topLevelComment"], video_id)
        respostas = tuple(
            _do_comentario(bruta, video_id)
            for bruta in (item.get("replies") or {}).get("comments", [])
        )
        conversas.append(ConversaColetada(topo, respostas))
    proxima = corpo.get("nextPageToken")
    return PaginaDeComentarios(tuple(conversas), str(proxima) if proxima else None)


def _motivo(dados: bytes) -> str:
    try:
        return str(json.loads(dados)["error"]["errors"][0]["reason"])
    except (ValueError, KeyError, IndexError, TypeError):
        return ""


def _erro_da_leitura(status: int, dados: bytes) -> Exception:
    motivo = _motivo(dados)
    if status == 429 or (status in (400, 403) and motivo in MOTIVOS_QUOTA):
        return QuotaExceededError("quota do YouTube esgotada na coleta de comentários")
    if status == 401 or status >= 500 or status == 408:
        return TemporaryJobError(f"YouTube indisponível para comentários (HTTP {status})")
    return ErroDeComentarios(
        f"YouTube recusou a leitura de comentários (HTTP {status}, motivo {motivo or '?'})"
    )


class ColetorDeComentariosYouTube:
    """Lê uma página por vez de todas as conversas do canal, da mais nova para a mais antiga."""

    def __init__(self, transporte: Transporte = transporte_urllib) -> None:
        self._transporte = transporte

    def pagina(
        self, token: str, canal_id: str, pagina_token: str | None = None
    ) -> PaginaDeComentarios:
        if not canal_id:
            raise ValueError("canal do YouTube sem ID")
        parametros = {
            "part": "snippet,replies",
            "allThreadsRelatedToChannelId": canal_id,
            "order": "time",
            "maxResults": str(TAMANHO_DA_PAGINA),
            "textFormat": "plainText",
        }
        if pagina_token:
            parametros["pageToken"] = pagina_token
        url = f"{URL_COMENTARIOS}?{urlencode(parametros)}"
        status, _cabecalhos, dados = self._transporte(
            "GET", url, {"Authorization": f"Bearer {token}"}, b"", TIMEOUT_SECONDS
        )
        if status != 200:
            raise _erro_da_leitura(status, dados)
        corpo: dict[str, Any] = json.loads(dados)
        return interpreta_pagina(corpo)

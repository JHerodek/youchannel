"""Leitura de comentários do Instagram (RF-32, EF-Q42, EF-Q43, F6-2-T02b).

Fontes (pesquisadas em 2026-12-17, ver `docs/INTEGRACOES.md`):
- `GET /<IG_USER_ID>/media`: mídias da conta profissional; filtra `media_type == VIDEO`.
- `GET /<IG_MEDIA_ID>/comments`: comentários de topo, da mais nova para a mais antiga; as respostas
  vêm pela expansão `replies`. Campo `like_count` do comentário é confirmado na doc.
- Não confirmado pela doc: paginação de `/comments` (segue `paging.next` se vier) e se mídias
  publicadas fora do app aparecem em `/media`. Ficam como pendência.

Dados do autor (`username`, `from`, `user`) não são pedidos nem lidos (RN-18).
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator, Mapping
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlencode

from youchannel_engine.comments.youtube import (
    ComentarioColetado,
    ConversaColetada,
    ErroDeComentarios,
    PaginaDeComentarios,
)
from youchannel_engine.jobs.errors import QuotaExceededError, TemporaryJobError
from youchannel_engine.publishers.youtube import transporte_urllib

BASE_GRAFICA = "https://graph.facebook.com/v27.0"
TIMEOUT_SECONDS = 30.0
# Código documentado de rate limit do Instagram Platform (página Rate Limiting).
CODIGO_DE_LIMITE_INSTAGRAM = 80002
# Código 190: token inválido ou expirado (erro de OAuth da Graph API).
CODIGO_DE_TOKEN = 190

Resposta = tuple[int, Mapping[str, str], bytes]
Transporte = Callable[[str, str, dict[str, str], bytes, float], Resposta]


def _erro_da_leitura(status: int, dados: bytes) -> Exception:
    codigo = None
    try:
        codigo = json.loads(dados)["error"].get("code")
    except (ValueError, KeyError, AttributeError, TypeError):
        codigo = None
    if status == 429 or codigo == CODIGO_DE_LIMITE_INSTAGRAM:
        return QuotaExceededError("limite de chamadas do Instagram atingido na coleta")
    if status == 401 or codigo == CODIGO_DE_TOKEN or status >= 500:
        return TemporaryJobError(f"Instagram indisponível para comentários (HTTP {status})")
    return ErroDeComentarios(f"Instagram recusou a leitura de comentários (HTTP {status})")


def _instante(texto: str) -> datetime:
    return datetime.fromisoformat(texto.replace("Z", "+00:00")).astimezone(UTC)


def _comentario(bruto: Mapping[str, Any], media_id: str, pai: str | None) -> ComentarioColetado:
    # Sem `username`, `from` ou `user` de propósito (RN-18).
    return ComentarioColetado(
        id_externo=str(bruto["id"]),
        id_video_externo=media_id,
        id_pai=pai,
        texto=str(bruto.get("text", "")),
        publicado_em=_instante(str(bruto["timestamp"])),
        curtidas=int(bruto.get("like_count", 0)),
    )


def interpreta_comentarios(corpo: Mapping[str, Any], media_id: str) -> PaginaDeComentarios:
    conversas: list[ConversaColetada] = []
    for item in corpo.get("data", []):
        topo = _comentario(item, media_id, None)
        respostas = tuple(
            _comentario(r, media_id, topo.id_externo)
            for r in (item.get("replies") or {}).get("data", [])
        )
        conversas.append(ConversaColetada(topo, respostas))
    proxima = (corpo.get("paging") or {}).get("next")
    return PaginaDeComentarios(tuple(conversas), str(proxima) if proxima else None)


class ColetorDeComentariosInstagram:
    def __init__(self, transporte: Transporte = transporte_urllib) -> None:
        self._transporte = transporte

    def _get(self, url: str, token: str) -> dict[str, Any]:
        status, _cabecalhos, dados = self._transporte(
            "GET", url, {"Authorization": f"Bearer {token}"}, b"", TIMEOUT_SECONDS
        )
        if status != 200:
            raise _erro_da_leitura(status, dados)
        corpo: dict[str, Any] = json.loads(dados)
        return corpo

    def videos(self, token: str, ig_user_id: str) -> list[str]:
        """IDs das mídias do tipo VIDEO (Reels incluídos), seguindo `paging.next` se houver."""
        ids: list[str] = []
        url: str | None = f"{BASE_GRAFICA}/{ig_user_id}/media?" + urlencode(
            {"fields": "id,media_type,timestamp"}
        )
        while url:
            corpo = self._get(url, token)
            ids.extend(
                str(m["id"]) for m in corpo.get("data", []) if m.get("media_type") == "VIDEO"
            )
            url = (corpo.get("paging") or {}).get("next")
        return ids

    def pagina(
        self, token: str, media_id: str, url_da_pagina: str | None = None
    ) -> PaginaDeComentarios:
        if url_da_pagina is None:
            url_da_pagina = f"{BASE_GRAFICA}/{media_id}/comments?" + urlencode(
                {"fields": "id,text,timestamp,like_count,replies{id,text,timestamp,like_count}"}
            )
        return interpreta_comentarios(self._get(url_da_pagina, token), media_id)


def sequencias_do_instagram(
    coletor: ColetorDeComentariosInstagram, token: str, ig_user_id: str
) -> Iterator[Iterator[PaginaDeComentarios]]:
    """Uma sequência de páginas por vídeo da conta, cada uma da mais nova para a mais antiga."""
    for media_id in coletor.videos(token, ig_user_id):
        yield _paginas_de_um_video(coletor, token, media_id)


def _paginas_de_um_video(
    coletor: ColetorDeComentariosInstagram, token: str, media_id: str
) -> Iterator[PaginaDeComentarios]:
    proxima: str | None = None
    while True:
        pagina = coletor.pagina(token, media_id, proxima)
        yield pagina
        if not pagina.proxima:
            return
        proxima = pagina.proxima

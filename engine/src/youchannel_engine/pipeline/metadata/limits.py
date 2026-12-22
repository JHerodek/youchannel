"""Limites de metadados por rede (RN-04) e ajuste automático.

Só entram valores com fonte registrada em `docs/INTEGRACOES.md` (EF-Q06, EF-Q38). Rede ou campo
sem fonte não tem limite aqui: nada é inventado (hashtags do TikTok seguem sem limite). O
limite de descrição vale para o texto enviado, que é a descrição seguida das hashtags
(`scheduler/dispatch.py`).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace

from youchannel_engine.pipeline.metadata.types import Network, NetworkMetadata


@dataclass(frozen=True, slots=True)
class NetworkLimits:
    """Limites de uma rede. `None` = sem valor confirmado em fonte oficial."""

    title_max: int | None = None
    description_max: int | None = None
    tags_total_max: int | None = None
    tag_max: int | None = None
    forbidden_chars: str = ""
    hashtags_max: int | None = None
    mentions_max: int | None = None
    description_utf16: bool = False  # TikTok mede a legenda em unidades UTF-16


# Fonte: https://developers.google.com/youtube/v3/docs/videos (snippet.title, description, tags).
LIMITS: dict[Network, NetworkLimits] = {
    "youtube": NetworkLimits(
        title_max=100,
        description_max=5000,
        tags_total_max=500,
        tag_max=100,
        forbidden_chars="<>",
        hashtags_max=60,  # EF-Q38
    ),
    # Fonte: "IG User > Media" (docs/INTEGRACOES.md) e EF-Q06: legenda de 2.200 caracteres,
    # 30 hashtags e 20 menções.
    "instagram": NetworkLimits(description_max=2200, hashtags_max=30, mentions_max=20),
    # Fonte: Content Posting API, direct post (docs/INTEGRACOES.md): 2.200 UTF-16 runes.
    "tiktok": NetworkLimits(description_max=2200, description_utf16=True),
}


@dataclass(frozen=True, slots=True)
class AdjustResult:
    metadata: NetworkMetadata
    adjustments: list[str] = field(default_factory=list)

    @property
    def adjusted(self) -> bool:
        return bool(self.adjustments)


def limits_for(network: Network) -> NetworkLimits | None:
    return LIMITS.get(network)


_HASHTAG_RE = re.compile(r"(?<!\w)#\w+")
_MENTION_RE = re.compile(r"(?<!\w)@[\w.]+")
_HASHTAG_SEPARATOR_RE = re.compile(r"[,\s]+")


def _split_hashtags(items: list[str], forbidden: str) -> list[str]:
    """Uma hashtag por item: vírgula e espaço separam; caracteres proibidos saem.

    A tela espelha a mesma regra (`separarHashtags` em `revisaoLogica.ts`).
    """
    text = _strip_chars(" ".join(items), forbidden)
    return [tag for tag in _HASHTAG_SEPARATOR_RE.split(text) if tag]


def _hashtag_count(description: str, hashtags: list[str]) -> int:
    """Hashtags do envio: as da lista mais as da descrição que não estão na lista (sem caixa)."""
    listed = {h.strip().casefold() for h in hashtags}
    extra = [h for h in _HASHTAG_RE.findall(description) if h.casefold() not in listed]
    return len(hashtags) + len(extra)


def _drop_last_matches(text: str, pattern: re.Pattern[str], keep: int) -> str:
    """Remove do texto as ocorrências de `pattern` além das `keep` primeiras."""
    count = 0

    def repl(m: re.Match[str]) -> str:
        nonlocal count
        count += 1
        return m.group(0) if count <= keep else ""

    return re.sub(r" {2,}", " ", pattern.sub(repl, text)).strip()


def _strip_chars(text: str, forbidden: str) -> str:
    return "".join(c for c in text if c not in forbidden) if forbidden else text


def _truncate(text: str, maximum: int) -> str:
    return text if len(text) <= maximum else text[:maximum].rstrip()


def _size(text: str, utf16: bool) -> int:
    return len(text.encode("utf-16-le")) // 2 if utf16 else len(text)


def _truncate_size(text: str, maximum: int, utf16: bool) -> str:
    """Corta no fim até medir no máximo `maximum`, sem partir um caractere ao meio."""
    if _size(text, utf16) <= maximum:
        return text
    out = text
    while out and _size(out, utf16) > maximum:
        out = out[:-1]
    return out.rstrip()


def _tag_cost(tag: str) -> int:
    # Tags com espaço contam 2 caracteres a mais (aspas), segundo a doc do YouTube.
    return len(tag) + (2 if " " in tag else 0)


def _fit_tags(tags: list[str], limits: NetworkLimits) -> list[str]:
    kept: list[str] = []
    seen: set[str] = set()
    total = 0
    for raw in tags:
        tag = _strip_chars(raw.strip(), limits.forbidden_chars)
        key = tag.casefold()
        if not tag or key in seen:
            continue
        if len(tag) == 1 and ord(tag) <= 255:  # tag de um caractere ASCII/Latin-1 é descartada
            continue
        if limits.tag_max is not None and len(tag) > limits.tag_max:
            continue
        cost = _tag_cost(tag) + (1 if kept else 0)  # separador entre tags conta no total
        if limits.tags_total_max is not None and total + cost > limits.tags_total_max:
            continue
        kept.append(tag)
        seen.add(key)
        total += cost
    return kept


def adjust_to_limits(network: Network, metadata: NetworkMetadata) -> AdjustResult:
    """Ajusta o que passa do limite e lista cada ajuste para a tela de revisão (RN-04)."""
    limits = limits_for(network)
    if limits is None:
        return AdjustResult(metadata)
    adjustments: list[str] = []

    title = _strip_chars(metadata.title, limits.forbidden_chars)
    if limits.title_max is not None:
        title = _truncate(title, limits.title_max)
    if title != metadata.title:
        adjustments.append(f"title: ajustado ao limite de {limits.title_max} caracteres")

    description = _strip_chars(metadata.description, limits.forbidden_chars)
    if any(c in limits.forbidden_chars for h in metadata.hashtags for c in h):
        adjustments.append("hashtags: removidos caracteres não permitidos")
    hashtags = _split_hashtags(metadata.hashtags, limits.forbidden_chars)
    if limits.hashtags_max is not None:
        # O limite vale para as hashtags da lista e as escritas na descrição, sem repetir.
        reduced = False
        while hashtags and _hashtag_count(description, hashtags) > limits.hashtags_max:
            hashtags = hashtags[:-1]
            reduced = True
        if _hashtag_count(description, hashtags) > limits.hashtags_max:
            description = _drop_last_matches(description, _HASHTAG_RE, limits.hashtags_max)
            reduced = True
        if reduced:
            adjustments.append(f"hashtags: reduzidas a {limits.hashtags_max}")
    if limits.mentions_max is not None and len(_MENTION_RE.findall(description)) > (
        limits.mentions_max
    ):
        description = _drop_last_matches(description, _MENTION_RE, limits.mentions_max)
        adjustments.append(f"menções: reduzidas a {limits.mentions_max}")
    if limits.description_max is not None:
        utf16 = limits.description_utf16
        # O envio concatena descrição e hashtags: o limite vale para o conjunto.
        while hashtags and _size(" ".join(hashtags), utf16) > limits.description_max:
            hashtags = hashtags[:-1]
            adjustments.append(f"hashtags: reduzidas a {len(hashtags)} (cabem no limite)")
        reserva = _size(" ".join(hashtags), utf16) + 1 if hashtags else 0
        description = _truncate_size(description, limits.description_max - reserva, utf16)
    if description != metadata.description:
        adjustments.append(
            f"description: ajustada ao limite de {limits.description_max} caracteres"
        )

    tags = _fit_tags(metadata.tags, limits)
    if tags != metadata.tags:
        adjustments.append(f"tags: reduzidas a {len(tags)} (limite de {limits.tags_total_max})")

    adjusted = replace(metadata, title=title, description=description, tags=tags, hashtags=hashtags)
    return AdjustResult(adjusted, adjustments)

"""Limites de metadados por rede (RN-04) e ajuste automático.

Só entram valores com fonte registrada em `docs/INTEGRACOES.md` (EF-Q06). Rede ou campo sem
fonte não tem limite aqui: nada é inventado. Instagram e TikTok ficam sem limites até F3-1-T01,
e o limite de hashtags do YouTube não foi encontrado na doc (decisão de F2-2-T05: só esse campo
fica sem limite).
"""

from __future__ import annotations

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


# Fonte: https://developers.google.com/youtube/v3/docs/videos (snippet.title, description, tags).
LIMITS: dict[Network, NetworkLimits] = {
    "youtube": NetworkLimits(
        title_max=100,
        description_max=5000,
        tags_total_max=500,
        tag_max=100,
        forbidden_chars="<>",
    ),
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


def _strip_chars(text: str, forbidden: str) -> str:
    return "".join(c for c in text if c not in forbidden) if forbidden else text


def _truncate(text: str, maximum: int) -> str:
    return text if len(text) <= maximum else text[:maximum].rstrip()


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
    if limits.description_max is not None:
        description = _truncate(description, limits.description_max)
    if description != metadata.description:
        adjustments.append(
            f"description: ajustada ao limite de {limits.description_max} caracteres"
        )

    tags = _fit_tags(metadata.tags, limits)
    if tags != metadata.tags:
        adjustments.append(f"tags: reduzidas a {len(tags)} (limite de {limits.tags_total_max})")

    hashtags = metadata.hashtags
    if limits.hashtags_max is not None and len(hashtags) > limits.hashtags_max:
        hashtags = hashtags[: limits.hashtags_max]
        adjustments.append(f"hashtags: reduzidas a {limits.hashtags_max}")

    adjusted = replace(metadata, title=title, description=description, tags=tags, hashtags=hashtags)
    return AdjustResult(adjusted, adjustments)

"""Formas dos metadados e a interface única do provedor de LLM (RF-04)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Protocol, get_args

Network = Literal["youtube", "instagram", "tiktok"]
NETWORKS: tuple[str, ...] = get_args(Network)


@dataclass(frozen=True, slots=True)
class NetworkMetadata:
    title: str
    description: str
    hashtags: list[str]
    tags: list[str]


class LLMClient(Protocol):
    """Provedor de LLM: recebe texto (sistema e usuário) e devolve texto bruto."""

    def complete(self, system: str, user: str) -> str: ...


class InvalidLLMOutputError(ValueError):
    """A resposta do LLM não é o JSON esperado. Tratada como falha temporária (RN-06)."""

"""Regras de cross-posting (RF-12, RN-10).

Uma regra leva um item a várias redes, na ordem da lista, com um intervalo fixo entre elas.
Intervalo 0 publica em todas ao mesmo tempo (RN-10). Os metadados de cada publicação são os da
sua rede (RF-12); esta função só calcula os horários.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from youchannel_engine.db.models import CrosspostRule

REDES_CONHECIDAS: tuple[str, ...] = ("youtube", "instagram", "tiktok")


@dataclass(frozen=True)
class Regra:
    nome: str
    redes: tuple[str, ...]
    intervalo_minutos: int = 0

    def __post_init__(self) -> None:
        if not self.nome.strip():
            raise ValueError("a regra precisa de um nome")
        if not self.redes:
            raise ValueError("a regra precisa de pelo menos uma rede")
        if len(set(self.redes)) != len(self.redes):
            raise ValueError("a mesma rede aparece mais de uma vez na regra")
        desconhecidas = [rede for rede in self.redes if rede not in REDES_CONHECIDAS]
        if desconhecidas:
            raise ValueError(f"redes desconhecidas: {', '.join(desconhecidas)}")
        if self.intervalo_minutos < 0:
            raise ValueError("o intervalo entre redes não pode ser negativo (RN-10)")


def de_linha(linha: CrosspostRule) -> Regra:
    return Regra(
        nome=linha.name,
        redes=tuple(linha.networks),
        intervalo_minutos=linha.interval_minutes,
    )


def horarios(regra: Regra, inicio: datetime) -> list[tuple[str, datetime]]:
    """Horário UTC de cada rede, na ordem da regra: início + i × intervalo."""
    if inicio.tzinfo is None:
        raise ValueError("horário sem fuso (RN-09: datas em UTC)")
    base = inicio.astimezone(UTC)
    return [
        (rede, base + timedelta(minutes=i * regra.intervalo_minutos))
        for i, rede in enumerate(regra.redes)
    ]

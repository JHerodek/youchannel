"""Política de retentativas da fila (RN-06), sem banco."""

from __future__ import annotations

import random
from datetime import timedelta

import pytest

from youchannel_engine.jobs.retry import MAX_RETRIES, retry_delay


@pytest.mark.parametrize(
    ("retentativa", "base_minutos"),
    [(1, 1), (2, 2), (3, 4), (4, 8), (5, 16)],
)
def test_rn06_delays_de_retentativa(retentativa: int, base_minutos: int) -> None:
    base = timedelta(minutes=base_minutos)

    # Jitter mínimo (rng.uniform -> 0) e máximo (perto de 1 -> +20%).
    assert retry_delay(retentativa, _rng_fixo(0.0)) == base
    espera_maxima = retry_delay(retentativa, _rng_fixo(0.999999))
    assert base < espera_maxima <= base * 1.2


def test_rn06_sao_5_retentativas() -> None:
    assert MAX_RETRIES == 5


@pytest.mark.parametrize("retentativa", [0, 6])
def test_rn06_retentativa_fora_do_intervalo(retentativa: int) -> None:
    with pytest.raises(ValueError, match="entre 1 e 5"):
        retry_delay(retentativa, random.Random(0))


class _rng_fixo(random.Random):
    """Gerador cujo `uniform` devolve sempre o mesmo valor (para testar os limites do jitter)."""

    def __init__(self, valor: float) -> None:
        super().__init__(0)
        self._valor = valor

    def uniform(self, a: float, b: float) -> float:
        return a + (b - a) * self._valor

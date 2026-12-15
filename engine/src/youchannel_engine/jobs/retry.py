"""Política de retentativas (RN-06): backoff exponencial com jitter.

Decisão de 2026-12-15 (F2-1-T02): uma execução inicial mais 5 retentativas, ou seja,
6 execuções no total. As esperas são 1, 2, 4, 8 e 16 min, cada uma com jitter de até 20%.
"""

from __future__ import annotations

import random
from datetime import timedelta

MAX_RETRIES = 5
BASE_DELAY = timedelta(minutes=1)
JITTER_RATIO = 0.2
QUOTA_DEFAULT_WAIT = timedelta(hours=1)


def retry_delay(retry_number: int, rng: random.Random) -> timedelta:
    """Espera antes da retentativa número `retry_number` (de 1 a `MAX_RETRIES`)."""
    if not 1 <= retry_number <= MAX_RETRIES:
        raise ValueError(f"retry_number deve estar entre 1 e {MAX_RETRIES}, veio {retry_number}")
    base = BASE_DELAY * (1 << (retry_number - 1))
    return base + base * rng.uniform(0, JITTER_RATIO)

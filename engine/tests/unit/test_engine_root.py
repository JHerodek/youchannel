"""Raiz do motor, com e sem empacotamento (RP-03)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from youchannel_engine.db.migrate import engine_root


def test_rp03_raiz_do_motor_no_codigo_fonte_e_a_pasta_engine() -> None:
    assert (engine_root() / "alembic.ini").is_file()
    assert (engine_root() / "migrations" / "env.py").is_file()


def test_rp03_raiz_do_motor_empacotado_e_a_pasta_de_recursos(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)

    assert engine_root() == tmp_path

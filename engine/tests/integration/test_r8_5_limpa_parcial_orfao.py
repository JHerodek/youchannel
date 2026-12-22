"""R8-5: temporários `*.parcial.*` deixados por um render interrompido somem na subida do motor."""

from __future__ import annotations

import logging
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.main import create_app

PARCIAIS = (
    "item-1-legendado.0a1b2c3d.parcial.mp4",
    "item-1-legendado.4e5f6a7b.parcial.mp4",
    "item-2-9x16.8c9d0e1f.parcial.mp4",
    "item-3-sem-silencios.2a3b4c5d.parcial.mkv",
)
FINAL = "item-1-legendado.mp4"


def _derivados(tmp_path: Path) -> tuple[Settings, Path]:
    dados = tmp_path / "dados"
    migrate_database(dados)
    pasta = dados / "derivados"
    pasta.mkdir()
    for nome in (*PARCIAIS, FINAL):
        (pasta / nome).touch()
    return Settings(port=8765, session_token="t" * 32, data_dir=dados), pasta


def test_r8_5_subida_apaga_parciais_orfaos_e_mantem_derivados(tmp_path: Path) -> None:
    settings, pasta = _derivados(tmp_path)

    with TestClient(create_app(settings)):
        assert [arquivo.name for arquivo in pasta.iterdir()] == [FINAL]


def test_r8_5_parcial_que_nao_pode_ser_apagado_nao_impede_a_subida(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    settings, pasta = _derivados(tmp_path)
    # Uma pasta com o nome do padrão faz o `unlink` falhar, como um arquivo preso.
    preso = pasta / "item-9-legendado.ffffffff.parcial.mp4"
    preso.mkdir()

    with caplog.at_level(logging.WARNING), TestClient(create_app(settings)):
        assert sorted(arquivo.name for arquivo in pasta.iterdir()) == sorted([FINAL, preso.name])
    assert preso.name in caplog.text

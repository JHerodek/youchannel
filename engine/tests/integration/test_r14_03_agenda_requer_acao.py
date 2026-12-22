"""Token do Google Agenda revogado vira `requires_action` até reconectar (R14-03, FL-04)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.main import create_app

TOKEN = "token-de-teste-da-sessao"
CORPO = {"access_token": "token-falso"}


@pytest.fixture
def app(tmp_path: Path) -> Iterator[FastAPI]:
    migrate_database(tmp_path / "dados")
    aplicacao = create_app(Settings(port=8765, session_token=TOKEN, data_dir=tmp_path / "dados"))
    aplicacao.state.criar_agenda = lambda token: "agenda@group.calendar.google.com"
    yield aplicacao
    aplicacao.state.engine.dispose()


@pytest.fixture
def cliente(app: FastAPI) -> TestClient:
    return TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"})


def test_r14_03_requer_acao_persiste_e_reconectar_limpa(cliente: TestClient) -> None:
    cliente.post("/api/v1/calendario/agenda", json=CORPO)

    marcada = cliente.post("/api/v1/calendario/requer-acao")

    assert marcada.status_code == 200
    assert marcada.json()["requires_action"] is True
    estado = cliente.get("/api/v1/calendario").json()
    assert estado["requires_action"] is True
    assert estado["connected"] is True

    reconectada = cliente.post("/api/v1/calendario/agenda", json=CORPO)

    assert "requires_action" not in reconectada.json()
    assert "requires_action" not in cliente.get("/api/v1/calendario").json()


def test_r14_03_sem_agenda_nao_ha_o_que_reconectar(cliente: TestClient) -> None:
    resposta = cliente.post("/api/v1/calendario/requer-acao")

    assert resposta.status_code == 200
    assert "requires_action" not in resposta.json()

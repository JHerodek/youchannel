"""Escolha do que sincronizar com o Google Agenda (RF-31, F6-1-T05b)."""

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


@pytest.fixture
def app(tmp_path: Path) -> Iterator[FastAPI]:
    migrate_database(tmp_path / "dados")
    aplicacao = create_app(Settings(port=8765, session_token=TOKEN, data_dir=tmp_path / "dados"))
    yield aplicacao
    aplicacao.state.engine.dispose()


def test_rf31_sincronizacao_padrao_e_gravada(app: FastAPI) -> None:
    cliente = TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"})

    assert cliente.get("/api/v1/calendario").json()["sync"] == "tudo"

    escolhida = cliente.put("/api/v1/calendario/sincronizacao", json={"mode": "publicacoes"})
    assert escolhida.status_code == 200
    assert escolhida.json()["sync"] == "publicacoes"
    assert cliente.get("/api/v1/calendario").json()["sync"] == "publicacoes"

    trocada = cliente.put("/api/v1/calendario/sincronizacao", json={"mode": "compromissos"})
    assert trocada.json()["sync"] == "compromissos"


def test_rf31_sincronizacao_rejeita_modo_desconhecido(app: FastAPI) -> None:
    cliente = TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"})
    resposta = cliente.put("/api/v1/calendario/sincronizacao", json={"mode": "tudo-e-mais"})
    assert resposta.status_code == 422
    assert cliente.get("/api/v1/calendario").json()["sync"] == "tudo"

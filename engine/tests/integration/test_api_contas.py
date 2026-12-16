"""Contas conectadas (RF-07): só a conta vai ao motor; o token fica no cofre do main (RN-08)."""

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
AUTH = {"Authorization": f"Bearer {TOKEN}"}


@pytest.fixture
def app(tmp_path: Path) -> Iterator[FastAPI]:
    migrate_database(tmp_path / "dados")
    aplicacao = create_app(Settings(port=8765, session_token=TOKEN, data_dir=tmp_path / "dados"))
    yield aplicacao
    aplicacao.state.engine.dispose()


def test_rf07_conectar_listar_e_desconectar_youtube(app: FastAPI) -> None:
    cliente = TestClient(app)
    criada = cliente.post(
        "/api/v1/accounts",
        json={"network": "youtube", "display_name": "Canal", "external_id": "UC123"},
        headers=AUTH,
    )
    assert criada.status_code == 201
    conta_id = criada.json()["id"]
    assert criada.json()["state"] == "conectada"

    lista = cliente.get("/api/v1/accounts", headers=AUTH).json()["items"]
    assert [c["external_id"] for c in lista] == ["UC123"]
    assert "token" not in criada.text

    assert cliente.delete(f"/api/v1/accounts/{conta_id}", headers=AUTH).status_code == 204
    apos = cliente.get("/api/v1/accounts", headers=AUTH).json()["items"]
    assert apos[0]["state"] == "desconectada"


def test_rf07_reconectar_a_mesma_conta_nao_duplica(app: FastAPI) -> None:
    cliente = TestClient(app)
    corpo = {"network": "youtube", "display_name": "Canal", "external_id": "UC123"}
    primeira = cliente.post("/api/v1/accounts", json=corpo, headers=AUTH).json()["id"]
    segunda = cliente.post("/api/v1/accounts", json=corpo, headers=AUTH).json()["id"]
    assert primeira == segunda


def test_rf07_rede_sem_adaptador_e_recusada(app: FastAPI) -> None:
    resposta = TestClient(app).post(
        "/api/v1/accounts",
        json={"network": "kwai", "display_name": "x", "external_id": "1"},
        headers=AUTH,
    )
    assert resposta.status_code == 422


def test_rf07_conta_instagram_conecta_e_reconecta_sem_duplicar(app: FastAPI) -> None:
    cliente = TestClient(app)
    corpo = {"network": "instagram", "display_name": "@canal", "external_id": "17841400000"}
    criada = cliente.post("/api/v1/accounts", json=corpo, headers=AUTH)
    assert criada.status_code == 201
    assert criada.json()["network"] == "instagram"
    assert criada.json()["state"] == "conectada"
    segunda = cliente.post("/api/v1/accounts", json=corpo, headers=AUTH).json()["id"]
    assert segunda == criada.json()["id"]


def test_rf07_conta_tiktok_conecta_com_open_id_e_reconecta_sem_duplicar(app: FastAPI) -> None:
    cliente = TestClient(app)
    corpo = {"network": "tiktok", "display_name": "Conta TikTok", "external_id": "open-id-teste"}
    criada = cliente.post("/api/v1/accounts", json=corpo, headers=AUTH)
    assert criada.status_code == 201
    assert criada.json()["network"] == "tiktok"
    assert criada.json()["state"] == "conectada"
    segunda = cliente.post("/api/v1/accounts", json=corpo, headers=AUTH).json()["id"]
    assert segunda == criada.json()["id"]

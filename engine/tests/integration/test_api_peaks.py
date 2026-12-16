"""API de horários de pico (RF-11): padrão semeado, edição, restauração e sugestão no fuso."""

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
    dados = tmp_path / "dados"
    migrate_database(dados)
    aplicacao = create_app(Settings(port=8765, session_token=TOKEN, data_dir=dados))
    yield aplicacao
    aplicacao.state.engine.dispose()


def test_rf11_padrao_semeado_com_fonte(app: FastAPI) -> None:
    corpo = TestClient(app).get("/api/v1/peaks", headers=AUTH).json()
    redes = {r["rede"]: r for r in corpo["redes"]}

    assert set(redes) == {"instagram", "tiktok", "youtube"}
    assert redes["youtube"]["janelas"] == [{"dia": 6, "inicio": 10, "fim": 11}]
    assert redes["instagram"]["janelas"] == redes["instagram"]["padrao"]
    assert redes["youtube"]["fonte"]["url"].startswith("https://buffer.com/")


def test_rf11_edita_e_restaura_padrao(app: FastAPI) -> None:
    cliente = TestClient(app)
    nova = {"janelas": [{"dia": 0, "inicio": 8, "fim": 9}]}

    editado = cliente.put("/api/v1/peaks/instagram", json=nova, headers=AUTH)
    assert editado.status_code == 200
    assert editado.json()["janelas"] == nova["janelas"]
    assert editado.json()["padrao"] != nova["janelas"]

    restaurado = cliente.post("/api/v1/peaks/instagram/restaurar", headers=AUTH).json()
    assert restaurado["janelas"] == restaurado["padrao"]


def test_rf11_edicao_invalida_recusada_sem_gravar(app: FastAPI) -> None:
    cliente = TestClient(app)
    antes = cliente.get("/api/v1/peaks", headers=AUTH).json()
    ruim = {"janelas": [{"dia": 0, "inicio": 20, "fim": 24}, {"dia": 1, "inicio": 5, "fim": 5}]}

    resposta = cliente.put("/api/v1/peaks/tiktok", json=ruim, headers=AUTH)

    assert resposta.status_code == 422
    assert cliente.get("/api/v1/peaks", headers=AUTH).json() == antes


def test_rf11_rede_sem_tabela_e_404(app: FastAPI) -> None:
    assert TestClient(app).get("/api/v1/peaks/kwai/proximo", headers=AUTH).status_code == 404


def test_rf11_proximo_pico_usa_fuso_configurado(app: FastAPI) -> None:
    cliente = TestClient(app)
    cliente.put("/api/v1/settings", json={"timezone": "Europe/Lisbon"}, headers=AUTH)

    corpo = cliente.get("/api/v1/peaks/youtube/proximo", headers=AUTH).json()

    assert corpo["fuso"] == "Europe/Lisbon"
    assert corpo["momento_utc"] is not None
    assert corpo["momento_utc"].endswith("Z") or "+00:00" in corpo["momento_utc"]

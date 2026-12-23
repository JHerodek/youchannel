"""R19-V1 (RF-12, RN-10): a regra de cross-posting é cadastrada pela API do motor."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import CrosspostRule
from youchannel_engine.main import create_app
from youchannel_engine.pipeline.automatico import regra_ativa

TOKEN = "token-de-teste-da-sessao"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
ROTA = "/api/v1/regras-cross-posting"


@pytest.fixture
def app(tmp_path: Path) -> Iterator[FastAPI]:
    pasta = tmp_path / "dados"
    migrate_database(pasta)
    aplicacao = create_app(Settings(port=8765, session_token=TOKEN, data_dir=pasta))
    yield aplicacao
    aplicacao.state.engine.dispose()


def test_rf12_usuario_cadastra_regra_com_as_tres_redes(app: FastAPI) -> None:
    cliente = TestClient(app)
    regra = {"networks": ["youtube", "instagram", "tiktok"], "interval_minutes": 120}

    resposta = cliente.put(ROTA, json=regra, headers=AUTH)

    assert resposta.status_code == 200
    assert cliente.get(ROTA, headers=AUTH).json() == regra
    with Session(app.state.engine) as session:
        ativa = regra_ativa(session)
    assert ativa.redes == ("youtube", "instagram", "tiktok")
    assert ativa.intervalo_minutos == 120


def test_rf12_sem_regra_a_leitura_devolve_a_padrao(app: FastAPI) -> None:
    resposta = TestClient(app).get(ROTA, headers=AUTH)

    assert resposta.status_code == 200
    assert resposta.json() == {"networks": ["youtube"], "interval_minutes": 0}


def test_rf12_gravar_substitui_a_regra_existente(app: FastAPI) -> None:
    cliente = TestClient(app)
    with Session(app.state.engine) as session:
        session.add(CrosspostRule(name="antiga", networks=["youtube"], interval_minutes=5))
        session.add(CrosspostRule(name="outra", networks=["tiktok"], interval_minutes=9))
        session.commit()

    nova = {"networks": ["tiktok", "youtube"], "interval_minutes": 0}
    assert cliente.put(ROTA, json=nova, headers=AUTH).status_code == 200

    with Session(app.state.engine) as session:
        linhas = session.scalars(select(CrosspostRule)).all()
        assert [(linha.networks, linha.interval_minutes) for linha in linhas] == [
            (["tiktok", "youtube"], 0)
        ]


@pytest.mark.parametrize(
    "corpo",
    [
        {"networks": [], "interval_minutes": 0},
        {"networks": ["facebook"], "interval_minutes": 0},
        {"networks": ["youtube", "youtube"], "interval_minutes": 0},
        {"networks": ["youtube"], "interval_minutes": -1},
        {"networks": ["youtube"], "interval_minutes": 10**12},
        {"networks": ["youtube"], "interval_minutes": 0, "name": "x"},
    ],
)
def test_rf12_regra_invalida_e_recusada_sem_gravar(app: FastAPI, corpo: dict[str, Any]) -> None:
    resposta = TestClient(app).put(ROTA, json=corpo, headers=AUTH)

    assert resposta.status_code == 422
    with Session(app.state.engine) as session:
        assert session.scalars(select(CrosspostRule)).all() == []


def test_rf12_rota_da_regra_exige_o_token_de_sessao(app: FastAPI) -> None:
    assert TestClient(app).get(ROTA).status_code == 401

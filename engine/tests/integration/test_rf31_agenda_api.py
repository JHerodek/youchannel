"""Google Agenda no motor: agenda criada uma vez e token fora do SQLite (RF-31, RN-08)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import Setting
from youchannel_engine.main import create_app
from youchannel_engine.publishers.google_calendar import ErroDaAgenda

TOKEN = "token-de-teste-da-sessao"
TOKEN_DO_GOOGLE = "ya29.token-do-google-nao-pode-ser-gravado"


@pytest.fixture
def app(tmp_path: Path) -> Iterator[FastAPI]:
    migrate_database(tmp_path / "dados")
    aplicacao = create_app(Settings(port=8765, session_token=TOKEN, data_dir=tmp_path / "dados"))
    yield aplicacao
    aplicacao.state.engine.dispose()


def test_rf31_cria_agenda_uma_vez(app: FastAPI) -> None:
    cliente = TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"})
    chamadas: list[str] = []

    def criar(token: str) -> str:
        chamadas.append(token)
        return "agenda-real@group.calendar.google.com"

    app.state.criar_agenda = criar

    assert cliente.get("/api/v1/calendario").json() == {
        "connected": False,
        "calendar_id": None,
        "name": "YouChannel",
        "sync": "tudo",
    }
    criada = cliente.post("/api/v1/calendario/agenda", json={"access_token": TOKEN_DO_GOOGLE})
    assert criada.status_code == 201
    assert criada.json()["calendar_id"] == "agenda-real@group.calendar.google.com"

    repetida = cliente.post("/api/v1/calendario/agenda", json={"access_token": TOKEN_DO_GOOGLE})
    assert repetida.json()["calendar_id"] == "agenda-real@group.calendar.google.com"
    assert chamadas == [TOKEN_DO_GOOGLE]
    assert cliente.get("/api/v1/calendario").json()["connected"] is True


def test_rn08_token_fora_do_sqlite(app: FastAPI) -> None:
    cliente = TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"})
    app.state.criar_agenda = lambda token: "agenda@group.calendar.google.com"

    assert (
        cliente.post(
            "/api/v1/calendario/agenda", json={"access_token": TOKEN_DO_GOOGLE}
        ).status_code
        == 201
    )

    with app.state.engine.connect() as conexao:
        valores = conexao.execute(select(Setting.value)).scalars().all()
    assert TOKEN_DO_GOOGLE not in valores
    assert all(TOKEN_DO_GOOGLE not in valor for valor in valores)


def test_rf31_falha_do_google_vira_502_sem_token(app: FastAPI) -> None:
    cliente = TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"})

    def falha(token: str) -> str:
        raise ErroDaAgenda("Falha ao falar com o Google Agenda: URLError")

    app.state.criar_agenda = falha

    resposta = cliente.post("/api/v1/calendario/agenda", json={"access_token": TOKEN_DO_GOOGLE})
    assert resposta.status_code == 502
    assert TOKEN_DO_GOOGLE not in resposta.text
    assert cliente.get("/api/v1/calendario").json()["connected"] is False


def test_rf31_modo_de_teste_cria_agenda_sem_rede(tmp_path: Path) -> None:
    migrate_database(tmp_path / "dados")
    app = create_app(
        Settings(port=8765, session_token=TOKEN, data_dir=tmp_path / "dados", fake_pipeline=True)
    )
    try:
        cliente = TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"})
        with cliente:
            criada = cliente.post("/api/v1/calendario/agenda", json={"access_token": "falso"})
        assert criada.status_code == 201
        assert criada.json()["calendar_id"] == "agenda-de-teste@youchannel.local"
    finally:
        app.state.engine.dispose()

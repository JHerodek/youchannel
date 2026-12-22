"""R18-06: recorrente só entra na primeira ocorrência, com aviso; status tem o último ciclo."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import Appointment
from youchannel_engine.main import create_app
from youchannel_engine.publishers.google_calendar import ErroHttpDaAgenda
from youchannel_engine.scheduler.calendar_sync.fake import AgendaFalsaDoGoogle

TOKEN = "token-de-teste-da-sessao"


@pytest.fixture
def app(tmp_path: Path) -> Iterator[FastAPI]:
    migrate_database(tmp_path / "dados")
    aplicacao = create_app(Settings(port=8765, session_token=TOKEN, data_dir=tmp_path / "dados"))
    yield aplicacao
    aplicacao.state.engine.dispose()


@pytest.fixture
def google() -> AgendaFalsaDoGoogle:
    return AgendaFalsaDoGoogle(datetime(2026, 12, 17, 12, 0, tzinfo=UTC))


@pytest.fixture
def cliente(app: FastAPI, google: AgendaFalsaDoGoogle) -> TestClient:
    app.state.criar_agenda = lambda token: "agenda@group.calendar.google.com"
    app.state.cliente_da_agenda = lambda token, calendario: google
    http = TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"})
    http.post("/api/v1/calendario/agenda", json={"access_token": "ya29"})
    return http


def _evento(titulo: str, **extra: Any) -> dict[str, Any]:
    return {
        "summary": titulo,
        "start": {"dateTime": "2026-12-18T14:00:00Z"},
        "end": {"dateTime": "2026-12-18T15:00:00Z"},
        **extra,
    }


def _sincronizar(cliente: TestClient) -> dict[str, Any]:
    resposta = cliente.post("/api/v1/calendario/sincronizar", json={"access_token": "ya29"})
    assert resposta.status_code == 200
    corpo: dict[str, Any] = resposta.json()
    return corpo


def _titulos(app: FastAPI) -> list[str]:
    with Session(app.state.engine) as session:
        return list(session.scalars(select(Appointment.title)))


def test_rf31_recorrente_importa_so_a_primeira_ocorrencia_e_avisa(
    app: FastAPI, google: AgendaFalsaDoGoogle, cliente: TestClient
) -> None:
    mestre = google.inserir(_evento("Live semanal", recurrence=["RRULE:FREQ=WEEKLY"]))
    google.inserir(_evento("Live semanal (remarcada)", recurringEventId=mestre["id"]))

    ciclo = _sincronizar(cliente)

    assert _titulos(app) == ["Live semanal"]
    assert any("Live semanal" in aviso and "primeira" in aviso for aviso in ciclo["avisos"])
    assert cliente.get("/api/v1/calendario").json()["recurring"] == ["Live semanal"]
    # O aviso de notificação não se repete; o da tela continua enquanto o evento existir.
    google.editar_no_google(mestre["id"], location="Estúdio")
    assert _sincronizar(cliente)["avisos"] == []
    assert cliente.get("/api/v1/calendario").json()["recurring"] == ["Live semanal"]

    google.apagar_no_google(mestre["id"])
    _sincronizar(cliente)
    assert "recurring" not in cliente.get("/api/v1/calendario").json()


def test_rf31_status_expoe_o_ultimo_ciclo_bem_sucedido(
    google: AgendaFalsaDoGoogle, cliente: TestClient
) -> None:
    assert "last_sync_at" not in cliente.get("/api/v1/calendario").json()
    antes = datetime.now(UTC)

    _sincronizar(cliente)

    gravado = cliente.get("/api/v1/calendario").json()["last_sync_at"]
    assert antes <= datetime.fromisoformat(gravado) <= datetime.now(UTC)

    def falha(sync_token: str | None) -> tuple[list[dict[str, Any]], str]:
        raise ErroHttpDaAgenda(500)

    google.listar = falha  # type: ignore[method-assign]
    resposta = cliente.post("/api/v1/calendario/sincronizar", json={"access_token": "ya29"})
    assert resposta.status_code == 502
    assert cliente.get("/api/v1/calendario").json()["last_sync_at"] == gravado

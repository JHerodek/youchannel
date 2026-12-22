"""Agenda apagada no Google pode ser recriada, só por ação do usuário (RF-31, R10-6)."""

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
from youchannel_engine.db.models import Appointment, CalendarLink, Setting
from youchannel_engine.main import create_app
from youchannel_engine.publishers.google_calendar import ErroDaAgenda, ErroHttpDaAgenda
from youchannel_engine.scheduler.calendar_sync.fake import AgendaFalsaDoGoogle
from youchannel_engine.scheduler.calendar_sync.sync import CHAVE_SYNC_TOKEN

TOKEN = "token-de-teste-da-sessao"
CORPO = {"access_token": "ya29.token-do-google"}


class Google:
    """Agendas em memória; apagar uma faz as chamadas a ela responderem 404."""

    def __init__(self) -> None:
        self.agendas: dict[str, AgendaFalsaDoGoogle] = {}
        self.apagadas: set[str] = set()
        self.criadas = 0

    def criar(self, _token: str) -> str:
        self.criadas += 1
        ident = f"agenda-{self.criadas}"
        self.agendas[ident] = AgendaFalsaDoGoogle(datetime(2026, 12, 17, 12, 0, tzinfo=UTC))
        return ident

    def cliente(self, _token: str, ident: str) -> Any:
        if ident in self.apagadas:

            class Apagada:
                def listar(self, sync_token: str | None) -> Any:
                    raise ErroHttpDaAgenda(404)

            return Apagada()
        return self.agendas[ident]


@pytest.fixture
def app(tmp_path: Path) -> Iterator[FastAPI]:
    migrate_database(tmp_path / "dados")
    aplicacao = create_app(Settings(port=8765, session_token=TOKEN, data_dir=tmp_path / "dados"))
    yield aplicacao
    aplicacao.state.engine.dispose()


@pytest.fixture
def google(app: FastAPI) -> Google:
    falso = Google()
    app.state.criar_agenda = falso.criar
    app.state.cliente_da_agenda = falso.cliente
    return falso


@pytest.fixture
def cliente(app: FastAPI) -> TestClient:
    return TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"})


def _conecta_sincroniza_e_apaga(app: FastAPI, cliente: TestClient, google: Google) -> None:
    with Session(app.state.engine) as session:
        agora = datetime(2026, 12, 17, 9, 0, tzinfo=UTC)
        session.add(
            Appointment(
                kind="reuniao",
                title="Diária",
                starts_at=datetime(2026, 12, 18, 14, 0, tzinfo=UTC),
                ends_at=datetime(2026, 12, 18, 15, 0, tzinfo=UTC),
                state="ativo",
                created_at=agora,
                updated_at=agora,
            )
        )
        session.commit()
    cliente.post("/api/v1/calendario/agenda", json=CORPO)
    assert cliente.post("/api/v1/calendario/sincronizar", json=CORPO).json()["enviados"] == 1
    google.apagadas.add("agenda-1")
    resposta = cliente.post("/api/v1/calendario/sincronizar", json=CORPO)
    assert resposta.json()["agenda_ausente"] is True


def test_r10_6_agenda_ausente_aparece_no_estado_sem_recriar_sozinha(
    app: FastAPI, cliente: TestClient, google: Google
) -> None:
    _conecta_sincroniza_e_apaga(app, cliente, google)

    estado = cliente.get("/api/v1/calendario").json()

    assert estado["connected"] is False
    assert estado["calendar_id"] == "agenda-1"
    assert google.criadas == 1


def test_r10_6_recriar_cria_agenda_nova_e_reenvia_os_eventos(
    app: FastAPI, cliente: TestClient, google: Google
) -> None:
    _conecta_sincroniza_e_apaga(app, cliente, google)

    recriada = cliente.post("/api/v1/calendario/agenda", json=CORPO).json()

    assert recriada["connected"] is True
    assert recriada["calendar_id"] == "agenda-2"
    with Session(app.state.engine) as session:
        assert session.get(Setting, CHAVE_SYNC_TOKEN) is None
        assert session.scalar(select(CalendarLink)) is None
    assert cliente.post("/api/v1/calendario/sincronizar", json=CORPO).json()["enviados"] == 1
    assert len(google.agendas["agenda-2"].eventos_ativos()) == 1


def test_r10_6_agenda_que_voltou_a_responder_nao_e_duplicada(
    app: FastAPI, cliente: TestClient, google: Google
) -> None:
    _conecta_sincroniza_e_apaga(app, cliente, google)
    google.apagadas.clear()

    estado = cliente.post("/api/v1/calendario/agenda", json=CORPO).json()

    assert estado == {**estado, "connected": True, "calendar_id": "agenda-1"}
    assert google.criadas == 1


def test_r10_6_falha_ao_recriar_mantem_o_estado(
    app: FastAPI, cliente: TestClient, google: Google
) -> None:
    _conecta_sincroniza_e_apaga(app, cliente, google)

    def falha(_token: str) -> str:
        raise ErroDaAgenda("Falha ao falar com o Google Agenda: URLError")

    app.state.criar_agenda = falha

    assert cliente.post("/api/v1/calendario/agenda", json=CORPO).status_code == 502
    estado = cliente.get("/api/v1/calendario").json()
    assert (estado["connected"], estado["calendar_id"]) == (False, "agenda-1")
    with Session(app.state.engine) as session:
        assert session.scalar(select(CalendarLink)) is not None


def test_r10_6_erro_ao_conferir_a_agenda_antiga_nao_cria_outra(
    app: FastAPI, cliente: TestClient, google: Google
) -> None:
    _conecta_sincroniza_e_apaga(app, cliente, google)

    class Fora:
        def listar(self, sync_token: str | None) -> Any:
            raise ErroHttpDaAgenda(503)

    app.state.cliente_da_agenda = lambda _token, _ident: Fora()

    assert cliente.post("/api/v1/calendario/agenda", json=CORPO).status_code == 502
    assert google.criadas == 1

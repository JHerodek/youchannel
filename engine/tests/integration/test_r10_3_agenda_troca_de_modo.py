"""Trocar o modo de sincronização da Agenda não perde eventos criados no Google (R10-3, RF-31).

A `AgendaComApagados` imita o Google real: com `showDeleted=true`, a listagem completa (sem
syncToken) também devolve os eventos apagados.
"""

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
from youchannel_engine.db.models import (
    Account,
    Appointment,
    CalendarLink,
    Item,
    Publication,
    Setting,
)
from youchannel_engine.main import create_app
from youchannel_engine.scheduler.calendar_sync.fake import AgendaFalsaDoGoogle

TOKEN = "token-de-teste-da-sessao"


class AgendaComApagados(AgendaFalsaDoGoogle):
    durante_a_listagem: Any = None

    def listar(self, sync_token: str | None) -> tuple[list[dict[str, Any]], str]:
        eventos, novo = super().listar(sync_token)
        if sync_token is None:
            eventos = [dict(e) for e in self._eventos.values()]
        if self.durante_a_listagem is not None:
            gancho, self.durante_a_listagem = self.durante_a_listagem, None
            gancho()
        return eventos, novo


@pytest.fixture
def google() -> AgendaComApagados:
    return AgendaComApagados(datetime(2026, 12, 17, 12, 0, tzinfo=UTC))


@pytest.fixture
def app(tmp_path: Path, google: AgendaComApagados) -> Iterator[FastAPI]:
    migrate_database(tmp_path / "dados")
    aplicacao = create_app(Settings(port=8765, session_token=TOKEN, data_dir=tmp_path / "dados"))
    aplicacao.state.cliente_da_agenda = lambda _token, _agenda: google
    with Session(aplicacao.state.engine) as session:
        session.add(Setting(key="google_calendar_id", value="agenda-de-teste"))
        session.commit()
    yield aplicacao
    aplicacao.state.engine.dispose()


def _cliente(app: FastAPI) -> TestClient:
    return TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"})


def _modo(app: FastAPI, modo: str) -> None:
    resposta = _cliente(app).put("/api/v1/calendario/sincronizacao", json={"mode": modo})
    assert resposta.status_code == 200


def _ciclo(app: FastAPI) -> dict[str, Any]:
    resposta = _cliente(app).post("/api/v1/calendario/sincronizar", json={"access_token": "t"})
    assert resposta.status_code == 200
    return dict(resposta.json())


def _evento_do_google(google: AgendaComApagados, **extra: Any) -> str:
    corpo = {
        "summary": "Criado no Google",
        "start": {"dateTime": "2026-12-20T14:00:00+00:00"},
        "end": {"dateTime": "2026-12-20T15:00:00+00:00"},
        **extra,
    }
    return str(google.inserir(corpo)["id"])


def _compromissos(app: FastAPI) -> list[Appointment]:
    with Session(app.state.engine) as session:
        return list(session.scalars(select(Appointment)).all())


def test_r10_3_evento_criado_fora_do_modo_vira_compromisso_ao_trocar(
    app: FastAPI, google: AgendaComApagados
) -> None:
    _modo(app, "publicacoes")
    _ciclo(app)
    _evento_do_google(google)
    _ciclo(app)
    assert _compromissos(app) == []

    _modo(app, "tudo")
    _ciclo(app)

    assert [c.title for c in _compromissos(app)] == ["Criado no Google"]


def test_r10_3_troca_de_modo_durante_o_ciclo_nao_grava_o_sync_token(
    app: FastAPI, google: AgendaComApagados
) -> None:
    _modo(app, "publicacoes")
    _evento_do_google(google)
    google.durante_a_listagem = lambda: _modo(app, "tudo")
    _ciclo(app)

    _ciclo(app)

    assert [c.title for c in _compromissos(app)] == ["Criado no Google"]


def test_r10_3_evento_antigo_apagado_nao_remove_o_vinculo_da_publicacao(
    app: FastAPI, google: AgendaComApagados
) -> None:
    with Session(app.state.engine) as session:
        item = Item(source_path="/videos/a.mp4", file_hash="a" * 64, state="pronto")
        conta = Account(
            network="youtube", display_name="Canal", external_id="UC", state="conectada"
        )
        session.add_all([item, conta])
        session.flush()
        session.add(
            Publication(
                item_id=item.id,
                account_id=conta.id,
                network="youtube",
                scheduled_for=datetime(2026, 12, 20, 14, 0, tzinfo=UTC),
                state="agendado",
            )
        )
        session.commit()
    _ciclo(app)
    (antigo,) = google.eventos_ativos()
    google.apagar_no_google(antigo)
    assert len(_ciclo(app)["perguntas"]) == 1
    (atual,) = google.eventos_ativos()

    _modo(app, "publicacoes")
    resultado = _ciclo(app)

    assert resultado["perguntas"] == []
    assert list(google.eventos_ativos()) == [atual]
    with Session(app.state.engine) as session:
        assert [v.google_event_id for v in session.scalars(select(CalendarLink))] == [atual]


def test_r10_3_evento_antigo_apagado_nao_cancela_o_compromisso(
    app: FastAPI, google: AgendaComApagados
) -> None:
    _evento_do_google(google)
    _ciclo(app)
    (compromisso,) = _compromissos(app)
    antigo = _evento_do_google(
        google,
        extendedProperties={"private": {"youchannel_id": f"compromisso:{compromisso.id}"}},
    )
    google.apagar_no_google(antigo)

    _modo(app, "compromissos")
    _ciclo(app)

    assert [c.state for c in _compromissos(app)] == ["ativo"]

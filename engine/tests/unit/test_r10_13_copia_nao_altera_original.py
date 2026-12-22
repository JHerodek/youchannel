"""Só o evento vinculado altera o original: cópia editada no Google é ignorada (R10-13, RF-31).

A cópia feita no Google leva a mesma propriedade `youchannel_id` do original, com outro ID.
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
from youchannel_engine.db.models import Account, Appointment, Item, Publication, Setting
from youchannel_engine.main import create_app
from youchannel_engine.scheduler.calendar_sync.fake import AgendaFalsaDoGoogle

TOKEN = "token-de-teste-da-sessao"
HORARIO = datetime(2026, 12, 20, 14, 0, tzinfo=UTC)
MOVIDO = {
    "start": {"dateTime": "2026-12-22T09:00:00+00:00"},
    "end": {"dateTime": "2026-12-22T10:00:00+00:00"},
}


@pytest.fixture
def google() -> AgendaFalsaDoGoogle:
    return AgendaFalsaDoGoogle(datetime(2026, 12, 17, 12, 0, tzinfo=UTC))


@pytest.fixture
def app(tmp_path: Path, google: AgendaFalsaDoGoogle) -> Iterator[FastAPI]:
    migrate_database(tmp_path / "dados")
    aplicacao = create_app(Settings(port=8765, session_token=TOKEN, data_dir=tmp_path / "dados"))
    aplicacao.state.cliente_da_agenda = lambda _token, _agenda: google
    with Session(aplicacao.state.engine) as session:
        session.add(Setting(key="google_calendar_id", value="agenda-de-teste"))
        session.commit()
    yield aplicacao
    aplicacao.state.engine.dispose()


def _ciclo(app: FastAPI) -> dict[str, Any]:
    cliente = TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"})
    resposta = cliente.post("/api/v1/calendario/sincronizar", json={"access_token": "t"})
    assert resposta.status_code == 200
    return dict(resposta.json())


def _copiar(google: AgendaFalsaDoGoogle, evento_id: str) -> str:
    """Duplica o evento como o Google faz: mesmas propriedades, outro ID."""
    original = google.evento(evento_id)
    corpo = {k: v for k, v in original.items() if k not in {"id", "etag", "updated", "status"}}
    return str(google.inserir(corpo)["id"])


def test_r10_13_copia_editada_nao_altera_o_compromisso_original(
    app: FastAPI, google: AgendaFalsaDoGoogle
) -> None:
    google.inserir(
        {
            "summary": "Original",
            "start": {"dateTime": "2026-12-20T14:00:00+00:00"},
            "end": {"dateTime": "2026-12-20T15:00:00+00:00"},
        }
    )
    _ciclo(app)
    (original,) = google.eventos_ativos()
    copia = _copiar(google, original)
    _ciclo(app)

    google.editar_no_google(copia, summary="Cópia editada", **MOVIDO)
    _ciclo(app)

    with Session(app.state.engine) as session:
        (compromisso,) = session.scalars(select(Appointment)).all()
        assert compromisso.title == "Original"
        assert compromisso.starts_at.replace(tzinfo=UTC) == HORARIO
    assert google.evento(original)["summary"] == "Original"
    assert google.evento(copia)["summary"] == "Cópia editada"


def test_r10_13_copia_movida_nao_reagenda_a_publicacao_original(
    app: FastAPI, google: AgendaFalsaDoGoogle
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
                scheduled_for=HORARIO,
                state="agendado",
                updated_at=datetime(2026, 12, 1, tzinfo=UTC),  # mais antigo que o Google
            )
        )
        session.commit()
    _ciclo(app)
    (original,) = google.eventos_ativos()
    copia = _copiar(google, original)
    _ciclo(app)

    google.editar_no_google(copia, **MOVIDO)
    resultado = _ciclo(app)

    assert resultado["avisos"] == []
    with Session(app.state.engine) as session:
        (publicacao,) = session.scalars(select(Publication)).all()
        assert publicacao.scheduled_for is not None
        assert publicacao.scheduled_for.replace(tzinfo=UTC) == HORARIO

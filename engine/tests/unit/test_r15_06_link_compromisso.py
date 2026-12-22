"""O link do compromisso vai ao Google Agenda e não se duplica na volta (R15-06, RF-30, RF-31)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import Appointment
from youchannel_engine.main import create_app
from youchannel_engine.scheduler.calendar_sync.fake import AgendaFalsaDoGoogle
from youchannel_engine.scheduler.calendar_sync.sync import sincronizar

LINK = "https://meet.example.com/abc-defg"
CRIADO = datetime(2026, 12, 17, 9, 0, tzinfo=UTC)


@pytest.fixture
def motor(tmp_path: Path) -> Iterator[Engine]:
    migrate_database(tmp_path)
    app = create_app(Settings(port=8765, session_token="t" * 32, data_dir=tmp_path))
    yield app.state.engine
    app.state.engine.dispose()


@pytest.fixture
def google() -> AgendaFalsaDoGoogle:
    return AgendaFalsaDoGoogle(datetime(2026, 12, 17, 12, 0, tzinfo=UTC))


def _criar(motor: Engine, local: str | None, notas: str | None) -> int:
    with Session(motor) as session:
        compromisso = Appointment(
            kind="reuniao",
            title="Reunião",
            starts_at=datetime(2026, 12, 18, 14, 0, tzinfo=UTC),
            ends_at=datetime(2026, 12, 18, 15, 0, tzinfo=UTC),
            location=local,
            link=LINK,
            notes=notas,
            state="ativo",
            created_at=CRIADO,
            updated_at=CRIADO,
        )
        session.add(compromisso)
        session.commit()
        return compromisso.id


def _ciclo(motor: Engine, google: AgendaFalsaDoGoogle, minutos: int = 0) -> None:
    agora = datetime(2026, 12, 17, 12, 0, tzinfo=UTC) + timedelta(minutes=minutos)
    with Session(motor) as session:
        sincronizar(session, google, agora, "tudo")


def _ler(motor: Engine, ident: int) -> tuple[str, str | None, str | None, str | None]:
    with Session(motor) as session:
        c = session.get(Appointment, ident)
        assert c is not None
        return c.title, c.location, c.link, c.notes


def test_rf31_compromisso_so_com_link_leva_o_link_como_local(
    motor: Engine, google: AgendaFalsaDoGoogle
) -> None:
    _criar(motor, None, "Pauta")

    _ciclo(motor, google)

    (evento,) = google.eventos_ativos().values()
    assert evento["location"] == LINK
    assert evento["description"] == "Pauta"


@pytest.mark.parametrize("notas", [None, "Pauta", "Pauta\n", f"Ver {LINK}\n{LINK}"])
def test_rf31_com_local_e_link_os_dois_chegam_ao_google(
    motor: Engine, google: AgendaFalsaDoGoogle, notas: str | None
) -> None:
    ident = _criar(motor, "Sala 2", notas)
    _ciclo(motor, google)
    (evento_id,) = google.eventos_ativos()
    assert google.evento(evento_id)["location"] == "Sala 2"
    assert google.evento(evento_id)["description"].split("\n")[-1] == LINK

    google.editar_no_google(evento_id, summary="Remarcada")
    _ciclo(motor, google, 10)

    assert _ler(motor, ident) == ("Remarcada", "Sala 2", LINK, notas)


def test_rf31_volta_do_google_nao_copia_o_link_para_o_local(
    motor: Engine, google: AgendaFalsaDoGoogle
) -> None:
    ident = _criar(motor, None, "Pauta")
    _ciclo(motor, google)
    (evento_id,) = google.eventos_ativos()

    google.editar_no_google(evento_id, summary="Remarcada")
    _ciclo(motor, google, 10)

    assert _ler(motor, ident) == ("Remarcada", None, LINK, "Pauta")


def test_rf31_texto_acrescentado_depois_do_link_nas_notas_nao_duplica(
    motor: Engine, google: AgendaFalsaDoGoogle
) -> None:
    ident = _criar(motor, "Sala 2", "Pauta")
    _ciclo(motor, google)
    (evento_id,) = google.eventos_ativos()

    descricao = google.evento(evento_id)["description"]
    google.editar_no_google(evento_id, description=f"{descricao}\nLevar contrato")
    _ciclo(motor, google, 10)

    assert _ler(motor, ident) == ("Reunião", "Sala 2", LINK, "Pauta\nLevar contrato")

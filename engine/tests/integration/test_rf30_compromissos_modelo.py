"""Modelos de compromisso e vínculo de agenda (RF-30, RF-31, RN-09; F6-1-T02)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import Appointment, CalendarLink
from youchannel_engine.db.session import create_sqlite_engine, database_path

BRASILIA = timezone(timedelta(hours=-3))


@pytest.fixture
def engine(tmp_path: Path) -> Engine:
    migrate_database(tmp_path / "dados")
    return create_sqlite_engine(database_path(tmp_path / "dados"))


def _compromisso(inicio: datetime, fim: datetime, kind: str = "gravacao") -> Appointment:
    return Appointment(
        kind=kind,
        title="Gravação do episódio",
        all_day=False,
        starts_at=inicio,
        ends_at=fim,
        state="ativo",
        created_at=datetime(2026, 12, 16, tzinfo=UTC),
        updated_at=datetime(2026, 12, 16, tzinfo=UTC),
    )


def test_rf30_compromisso_em_utc(engine: Engine) -> None:
    # Quinta 14:00–16:00 de Brasília, como no exemplo do RF-30.
    inicio = datetime(2026, 12, 17, 14, 0, tzinfo=BRASILIA)
    fim = datetime(2026, 12, 17, 16, 0, tzinfo=BRASILIA)
    with Session(engine) as session:
        compromisso = _compromisso(inicio, fim)
        session.add(compromisso)
        session.commit()
        compromisso_id = compromisso.id

    with engine.connect() as conn:
        bruto = conn.execute(text("SELECT starts_at, ends_at FROM appointments")).one()
    assert bruto == ("2026-12-17 17:00:00.000000", "2026-12-17 19:00:00.000000")

    with Session(engine) as session:
        lido = session.get(Appointment, compromisso_id)
        assert lido is not None
        assert lido.starts_at == inicio
        assert lido.starts_at.utcoffset() == timedelta(0)


def test_rf30_fim_depois_do_inicio(engine: Engine) -> None:
    inicio = datetime(2026, 12, 17, 14, 0, tzinfo=UTC)
    with Session(engine) as session:
        session.add(_compromisso(inicio, inicio))
        with pytest.raises(IntegrityError, match="ends_after_start"):
            session.commit()
        session.rollback()


def test_rf30_tipo_restrito_aos_valores_da_ef(engine: Engine) -> None:
    inicio = datetime(2026, 12, 17, 14, 0, tzinfo=UTC)
    with Session(engine) as session:
        session.add(_compromisso(inicio, inicio + timedelta(hours=1), kind="festa"))
        with pytest.raises(IntegrityError, match="kind_values"):
            session.commit()
        session.rollback()


def test_rf31_vinculo_aponta_um_alvo_so(engine: Engine) -> None:
    inicio = datetime(2026, 12, 17, 14, 0, tzinfo=UTC)
    with Session(engine) as session:
        session.add(_compromisso(inicio, inicio + timedelta(hours=1)))
        session.commit()

    with Session(engine) as session:
        compromisso = session.query(Appointment).one()
        session.add(CalendarLink(google_event_id="evt-1"))
        with pytest.raises(IntegrityError, match="exactly_one_target"):
            session.commit()
        session.rollback()

    with Session(engine) as session:
        compromisso = session.query(Appointment).one()
        session.add(
            CalendarLink(
                appointment_id=compromisso.id,
                publication_id=999,
                google_event_id="evt-2",
            )
        )
        with pytest.raises(IntegrityError, match="exactly_one_target"):
            session.commit()
        session.rollback()

    with Session(engine) as session:
        compromisso = session.query(Appointment).one()
        session.add(CalendarLink(appointment_id=compromisso.id, google_event_id="evt-3"))
        session.commit()

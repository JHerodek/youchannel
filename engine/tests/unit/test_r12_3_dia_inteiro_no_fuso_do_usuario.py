"""Publicação movida para dia inteiro no Google usa o fuso do usuário (R12-3, RF-31, RN-09)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from youchannel_engine.db.models import Account, Base, Item, Publication, Setting
from youchannel_engine.scheduler.calendar_sync.fake import AgendaFalsaDoGoogle
from youchannel_engine.scheduler.calendar_sync.sync import sincronizar

AGORA = datetime(2026, 12, 17, 12, 0, tzinfo=UTC)


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    motor = create_engine(f"sqlite:///{tmp_path / 'dados.db'}")
    Base.metadata.create_all(motor)
    yield motor
    motor.dispose()


@pytest.mark.parametrize("fuso", ["Europe/Lisbon", "Asia/Tokyo"])
def test_r12_3_publicacao_em_dia_inteiro_comeca_no_dia_local_do_usuario(
    engine: Engine, fuso: str
) -> None:
    google = AgendaFalsaDoGoogle(AGORA)
    with Session(engine) as session:
        session.add(Setting(key="timezone", value=fuso))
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
                updated_at=datetime(2026, 12, 1, tzinfo=UTC),  # mais antigo que o Google
            )
        )
        session.commit()
        sincronizar(session, google, AGORA)
    (evento_id,) = google.eventos_ativos()

    google.editar_no_google(evento_id, start={"date": "2026-12-22"}, end={"date": "2026-12-23"})
    with Session(engine) as session:
        sincronizar(session, google, AGORA)

    with Session(engine) as session:
        (publicacao,) = session.scalars(select(Publication)).all()
        assert publicacao.scheduled_for is not None
        esperado = datetime(2026, 12, 22, tzinfo=ZoneInfo(fuso))
        assert publicacao.scheduled_for.replace(tzinfo=UTC) == esperado.astimezone(UTC)

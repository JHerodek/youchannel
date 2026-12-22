"""Transição automática não desfaz o horário alterado no Google (R15-01, RN-19, FL-04).

Só a edição do usuário conta no desempate "a edição mais recente vence": o tique e a
desconexão da conta mudam o estado da publicação sem mexer no `updated_at`.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi import FastAPI
from sqlalchemy.orm import Session

from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import Account, Item, Publication
from youchannel_engine.jobs.queue import JobQueue
from youchannel_engine.main import create_app
from youchannel_engine.scheduler.calendar_sync.fake import AgendaFalsaDoGoogle
from youchannel_engine.scheduler.calendar_sync.sync import sincronizar
from youchannel_engine.scheduler.dispatch import enfileira_vencidas, marca_requer_acao_da_conta

# Relativo ao relógio real: a desconexão da conta usa `datetime.now`.
ORIGINAL = datetime.now(UTC).replace(microsecond=0) + timedelta(days=2)
NOVO = ORIGINAL + timedelta(hours=7)
INICIO = datetime.now(UTC).replace(microsecond=0) - timedelta(days=1)


@pytest.fixture
def app(tmp_path: Path) -> Iterator[FastAPI]:
    migrate_database(tmp_path / "dados")
    aplicacao = create_app(Settings(port=8765, session_token="t", data_dir=tmp_path / "dados"))
    yield aplicacao
    aplicacao.state.engine.dispose()


def _publicacao_movida_no_google(app: FastAPI) -> tuple[AgendaFalsaDoGoogle, int, int, str]:
    """Publicação no TikTok sincronizada e depois movida de ORIGINAL para NOVO no Google."""
    with Session(app.state.engine) as session:
        item = Item(source_path="/videos/corte.mp4", file_hash="a" * 64, state="pronto")
        conta = Account(
            network="tiktok", display_name="Perfil", external_id="tt-1", state="conectada"
        )
        session.add_all([item, conta])
        session.flush()
        publicacao = Publication(
            item_id=item.id,
            account_id=conta.id,
            network="tiktok",
            scheduled_for=ORIGINAL,
            state="agendado",
            updated_at=INICIO,
        )
        session.add(publicacao)
        session.commit()
        publicacao_id, conta_id = publicacao.id, conta.id

    google = AgendaFalsaDoGoogle(INICIO)
    with Session(app.state.engine) as session:
        sincronizar(session, google, INICIO)
    (evento_id,) = google.eventos_ativos()
    google.editar_no_google(
        evento_id,
        start={"dateTime": NOVO.isoformat(), "timeZone": "UTC"},
        end={"dateTime": (NOVO + timedelta(minutes=30)).isoformat(), "timeZone": "UTC"},
    )
    return google, publicacao_id, conta_id, evento_id


def _confere_horario_do_google(
    app: FastAPI,
    google: AgendaFalsaDoGoogle,
    publicacao_id: int,
    evento_id: str,
    agora: datetime,
) -> None:
    with Session(app.state.engine) as session:
        resultado = sincronizar(session, google, agora)

    assert resultado.avisos == []
    assert datetime.fromisoformat(google.evento(evento_id)["start"]["dateTime"]) == NOVO
    with Session(app.state.engine) as session:
        publicacao = session.get(Publication, publicacao_id)
        assert publicacao is not None
        assert publicacao.scheduled_for == NOVO


def test_r15_01_atrasado_nao_desfaz_horario_do_google(app: FastAPI) -> None:
    google, publicacao_id, _conta, evento_id = _publicacao_movida_no_google(app)
    # O PC liga depois da tolerância do horário antigo e antes do horário novo.
    agora = ORIGINAL + timedelta(hours=3)

    enfileira_vencidas(app.state.engine, JobQueue(app.state.engine), agora)

    with Session(app.state.engine) as session:
        publicacao = session.get(Publication, publicacao_id)
        assert publicacao is not None
        assert publicacao.state == "atrasado"
    _confere_horario_do_google(app, google, publicacao_id, evento_id, agora)


def test_r15_01_requer_acao_nao_desfaz_horario_do_google(app: FastAPI) -> None:
    google, publicacao_id, conta_id, evento_id = _publicacao_movida_no_google(app)

    with Session(app.state.engine) as session:
        assert marca_requer_acao_da_conta(session, conta_id) == [publicacao_id]
        session.commit()

    _confere_horario_do_google(app, google, publicacao_id, evento_id, datetime.now(UTC))


def test_r15_01_enfileirada_e_requer_acao_nao_desfazem_horario_do_google(app: FastAPI) -> None:
    google, publicacao_id, conta_id, evento_id = _publicacao_movida_no_google(app)
    # O tique enfileira no horário antigo antes de sincronizar e a conta cai em seguida.
    agora = ORIGINAL + timedelta(minutes=10)

    assert enfileira_vencidas(app.state.engine, JobQueue(app.state.engine), agora) == [
        publicacao_id
    ]
    with Session(app.state.engine) as session:
        assert marca_requer_acao_da_conta(session, conta_id) == [publicacao_id]
        session.commit()

    _confere_horario_do_google(app, google, publicacao_id, evento_id, agora)

"""R11-7: reagendar para um horário já passado é recusado e nada é enviado."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from test_api_publicacoes import AMANHA, AUTH, TOKEN, _semeia
from test_rf31_sincroniza_agenda import _ciclo, _evento_de_publicacao, _horario, _publicacao

from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import Publication
from youchannel_engine.main import create_app
from youchannel_engine.scheduler.calendar_sync.fake import AgendaFalsaDoGoogle


@pytest.fixture
def app(tmp_path: Path) -> Iterator[FastAPI]:
    migrate_database(tmp_path / "dados")
    aplicacao = create_app(Settings(port=8765, session_token=TOKEN, data_dir=tmp_path / "dados"))
    yield aplicacao
    aplicacao.state.engine.dispose()


@pytest.mark.parametrize("estado", ["agendado", "atrasado", "falhou"])
def test_r11_7_reagendar_para_o_passado_recusado_sem_mudar(app: FastAPI, estado: str) -> None:
    (pid,) = _semeia(app, [("youtube", estado)])

    resposta = TestClient(app).post(
        f"/api/v1/publications/{pid}/reagendar",
        json={"scheduled_for": (datetime.now(UTC) - timedelta(minutes=1)).isoformat()},
        headers=AUTH,
    )

    assert resposta.status_code == 422
    assert resposta.headers["content-type"].startswith("application/problem+json")
    assert resposta.json()["detail"] == "o horário escolhido já passou"
    with Session(app.state.engine) as session:
        publicacao = session.get(Publication, pid)
        assert publicacao is not None
        assert publicacao.state == estado
        assert publicacao.scheduled_for is not None
        assert publicacao.scheduled_for.replace(tzinfo=UTC) == AMANHA


def test_r11_7_reagendar_para_o_futuro_continua_funcionando(app: FastAPI) -> None:
    (pid,) = _semeia(app, [("youtube", "agendado")])

    resposta = TestClient(app).post(
        f"/api/v1/publications/{pid}/reagendar",
        json={"scheduled_for": (datetime.now(UTC) + timedelta(hours=1)).isoformat()},
        headers=AUTH,
    )

    assert resposta.status_code == 200
    assert resposta.json()["state"] == "agendado"


def test_r11_7_mover_evento_para_o_passado_nao_reagenda(
    app: FastAPI,
) -> None:
    google = AgendaFalsaDoGoogle(datetime(2026, 12, 17, 12, 0, tzinfo=UTC))
    original = datetime(2026, 12, 20, 10, 0, tzinfo=UTC)
    pid = _publicacao(app, original, "agendado")
    _ciclo(app, google, datetime(2026, 12, 17, 11, 0, tzinfo=UTC))
    evento = _evento_de_publicacao(google, pid)
    google.editar_no_google(
        evento["id"],
        start=_horario("2026-12-16T18:00:00Z"),
        end=_horario("2026-12-16T18:30:00Z"),
    )

    resultado = _ciclo(app, google, datetime(2026, 12, 17, 12, 0, tzinfo=UTC))

    assert resultado.avisos == [
        f"O horário da publicação {pid} não mudou: o horário escolhido já passou."
    ]
    with Session(app.state.engine) as session:
        publicacao = session.get(Publication, pid)
        assert publicacao is not None
        assert publicacao.state == "agendado"
        assert publicacao.scheduled_for is not None
        assert publicacao.scheduled_for.replace(tzinfo=UTC) == original
    # O evento volta ao horário do app.
    assert _evento_de_publicacao(google, pid)["start"]["dateTime"].startswith("2026-12-20T10:00")

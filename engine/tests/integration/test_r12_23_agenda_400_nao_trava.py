"""Um 400 num envio não trava os envios seguintes da agenda (R12-23, RF-31)."""

from __future__ import annotations

import logging
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from sqlalchemy import select
from sqlalchemy.orm import Session

from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import Appointment, CalendarLink
from youchannel_engine.main import create_app
from youchannel_engine.publishers.google_calendar import ErroDaAgenda, ErroHttpDaAgenda
from youchannel_engine.scheduler.calendar_sync.fake import AgendaFalsaDoGoogle
from youchannel_engine.scheduler.calendar_sync.sync import Resultado, sincronizar

AGORA = datetime(2026, 12, 17, 12, 0, tzinfo=UTC)
HORARIO = datetime(2026, 12, 20, 14, 0, tzinfo=UTC)


class Agenda(AgendaFalsaDoGoogle):
    """Recusa com `erro` os eventos de título "A" (POST e PATCH) e anota as tentativas."""

    def __init__(self) -> None:
        super().__init__(AGORA)
        self.erro: ErroDaAgenda | None = None
        self.tentativas: list[str] = []

    def _tentar(self, corpo: dict[str, Any]) -> None:
        self.tentativas.append(corpo["summary"])
        if self.erro is not None and corpo["summary"].startswith("A"):
            raise self.erro

    def inserir(self, corpo: dict[str, Any]) -> dict[str, Any]:
        self._tentar(corpo)
        return super().inserir(corpo)

    def atualizar(self, evento_id: str, corpo: dict[str, Any]) -> dict[str, Any]:
        self._tentar(corpo)
        return super().atualizar(evento_id, corpo)


@pytest.fixture
def app(tmp_path: Path) -> Iterator[FastAPI]:
    migrate_database(tmp_path / "dados")
    aplicacao = create_app(Settings(port=8765, session_token="t", data_dir=tmp_path / "dados"))
    yield aplicacao
    aplicacao.state.engine.dispose()


def _ciclo(app: FastAPI, google: Agenda, minutos: int = 0) -> Resultado:
    with Session(app.state.engine) as session:
        return sincronizar(session, google, AGORA + timedelta(minutes=minutos))


def _dois_compromissos(app: FastAPI) -> tuple[int, int]:
    with Session(app.state.engine) as session:
        compromissos = [
            Appointment(
                kind="outro",
                title=titulo,
                starts_at=HORARIO,
                ends_at=HORARIO + timedelta(hours=1),
                updated_at=datetime(2026, 12, 1, tzinfo=UTC),
            )
            for titulo in ("A", "B")
        ]
        session.add_all(compromissos)
        session.commit()
        return compromissos[0].id, compromissos[1].id


def _editar(app: FastAPI, ids: tuple[int, int]) -> None:
    with Session(app.state.engine) as session:
        for ident in ids:
            compromisso = session.get_one(Appointment, ident)
            compromisso.title = f"{compromisso.title} novo"
            compromisso.updated_at = AGORA + timedelta(minutes=30)
        session.commit()


def _vinculados(app: FastAPI) -> set[int | None]:
    with Session(app.state.engine) as session:
        return {link.appointment_id for link in session.scalars(select(CalendarLink))}


def _titulos(google: Agenda) -> list[str]:
    return sorted(e["summary"] for e in google.eventos_ativos().values())


def test_r12_23_400_na_insercao_nao_trava_os_envios_seguintes(
    app: FastAPI, caplog: pytest.LogCaptureFixture
) -> None:
    primeiro, segundo = _dois_compromissos(app)
    google = Agenda()
    google.erro = ErroHttpDaAgenda(400)

    with caplog.at_level(logging.WARNING):
        resultado = _ciclo(app, google)

    assert resultado.enviados == 1
    assert _titulos(google) == ["B"]
    assert _vinculados(app) == {segundo}
    assert f"appointment_id={primeiro}" in caplog.text

    # O recusado segue pendente e é tentado de novo no ciclo seguinte.
    google.tentativas.clear()
    assert _ciclo(app, google, 15).enviados == 0
    assert google.tentativas == ["A"]

    google.erro = None
    assert _ciclo(app, google, 30).enviados == 1
    assert _titulos(google) == ["A", "B"]
    assert _vinculados(app) == {primeiro, segundo}


def test_r12_23_400_na_atualizacao_nao_trava_os_envios_seguintes(app: FastAPI) -> None:
    ids = _dois_compromissos(app)
    google = Agenda()
    _ciclo(app, google)
    _editar(app, ids)
    google.erro = ErroHttpDaAgenda(400)

    assert _ciclo(app, google, 60).enviados == 1
    assert _titulos(google) == ["A", "B novo"]

    google.tentativas.clear()
    assert _ciclo(app, google, 75).enviados == 0
    assert google.tentativas == ["A novo"]

    google.erro = None
    assert _ciclo(app, google, 90).enviados == 1
    assert _titulos(google) == ["A novo", "B novo"]


@pytest.mark.parametrize(
    "erro",
    [ErroHttpDaAgenda(s) for s in (401, 403, 429, 500)] + [ErroDaAgenda("timeout")],
    ids=["401", "403", "429", "500", "rede"],
)
@pytest.mark.parametrize("envio", ["insercao", "atualizacao"])
def test_r12_23_erro_retentavel_continua_interrompendo_o_ciclo(
    app: FastAPI, envio: str, erro: ErroDaAgenda
) -> None:
    ids = _dois_compromissos(app)
    google = Agenda()
    if envio == "atualizacao":
        _ciclo(app, google)
        _editar(app, ids)
    google.tentativas.clear()
    google.erro = erro

    with pytest.raises(type(erro)) as recebido:
        _ciclo(app, google, 60)

    assert recebido.value is erro
    assert len(google.tentativas) == 1

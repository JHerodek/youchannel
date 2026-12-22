"""Um envio que falha não descarta as perguntas e os avisos do ciclo (R12-27, RN-19)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import Account, Appointment, Item, Publication, Setting
from youchannel_engine.main import create_app
from youchannel_engine.publishers.google_calendar import ErroHttpDaAgenda
from youchannel_engine.scheduler.calendar_sync.fake import AgendaFalsaDoGoogle
from youchannel_engine.scheduler.calendar_sync.sync import Resultado, sincronizar

AGORA = datetime(2026, 12, 17, 12, 0, tzinfo=UTC)
HORARIO = datetime(2099, 12, 20, 14, 0, tzinfo=UTC)
TOKEN = "token-de-teste-da-sessao"


class Agenda(AgendaFalsaDoGoogle):
    """Com `falhar`, todo POST e PATCH responde 503."""

    def __init__(self) -> None:
        super().__init__(AGORA)
        self.falhar = False

    def inserir(self, corpo: dict[str, Any]) -> dict[str, Any]:
        if self.falhar:
            raise ErroHttpDaAgenda(503)
        return super().inserir(corpo)

    def atualizar(self, evento_id: str, corpo: dict[str, Any]) -> dict[str, Any]:
        if self.falhar:
            raise ErroHttpDaAgenda(503)
        return super().atualizar(evento_id, corpo)


@pytest.fixture
def app(tmp_path: Path) -> Iterator[FastAPI]:
    migrate_database(tmp_path / "dados")
    aplicacao = create_app(Settings(port=8765, session_token=TOKEN, data_dir=tmp_path / "dados"))
    yield aplicacao
    aplicacao.state.engine.dispose()


def _ciclo(app: FastAPI, google: Agenda, minutos: int = 0) -> Resultado:
    with Session(app.state.engine) as session:
        return sincronizar(session, google, AGORA + timedelta(minutes=minutos))


def _publicacao(app: FastAPI, estado: str) -> int:
    with Session(app.state.engine) as session:
        item = Item(source_path="/videos/a.mp4", file_hash="a" * 64, state="pronto")
        conta = Account(
            network="youtube", display_name="Canal", external_id="UC", state="conectada"
        )
        session.add_all([item, conta])
        session.flush()
        publicacao = Publication(
            item_id=item.id,
            account_id=conta.id,
            network="youtube",
            state=estado,
            scheduled_for=HORARIO,
            updated_at=datetime(2026, 12, 1, tzinfo=UTC),
        )
        session.add(publicacao)
        session.commit()
        return publicacao.id


def _excluir_no_google(app: FastAPI, google: Agenda) -> int:
    ident = _publicacao(app, "agendado")
    _ciclo(app, google)
    (evento_id,) = google.eventos_ativos()
    google.apagar_no_google(evento_id)
    return ident


def test_r12_27_pergunta_de_cancelar_fica_no_resultado_com_envio_falho(app: FastAPI) -> None:
    google = Agenda()
    ident = _excluir_no_google(app, google)
    google.falhar = True

    resultado = _ciclo(app, google, 5)

    assert resultado.perguntas == [f"Cancelar a publicação {ident}?"]
    assert resultado.falha is not None
    assert "503" in resultado.falha
    assert google.eventos_ativos() == {}

    # O envio que falhou segue pendente: o ciclo seguinte recria o evento.
    google.falhar = False
    seguinte = _ciclo(app, google, 10)
    assert seguinte.falha is None
    assert len(google.eventos_ativos()) == 1


def test_r12_27_aviso_de_horario_desfeito_fica_no_resultado_com_envio_falho(
    app: FastAPI,
) -> None:
    google = Agenda()
    ident = _publicacao(app, "publicado")
    _ciclo(app, google)
    (evento_id,) = google.eventos_ativos()
    novo = HORARIO + timedelta(days=1)
    google.editar_no_google(
        evento_id,
        start={"dateTime": novo.isoformat()},
        end={"dateTime": (novo + timedelta(minutes=30)).isoformat()},
    )
    google.falhar = True

    resultado = _ciclo(app, google, 5)

    assert resultado.avisos == [
        f"O horário da publicação {ident} não mudou: ela já foi enviada ou está em envio."
    ]
    assert resultado.falha is not None


def test_r12_27_sem_falha_o_resultado_nao_muda(app: FastAPI) -> None:
    google = Agenda()
    ident = _excluir_no_google(app, google)

    resultado = _ciclo(app, google, 5)

    assert resultado.perguntas == [f"Cancelar a publicação {ident}?"]
    assert resultado.falha is None
    assert resultado.enviados == 1
    assert len(google.eventos_ativos()) == 1


def test_r12_27_rota_devolve_a_pergunta_junto_com_a_falha(app: FastAPI) -> None:
    google = Agenda()
    ident = _excluir_no_google(app, google)
    with Session(app.state.engine) as session:
        session.add(Setting(key="google_calendar_id", value="agenda"))
        session.commit()
    app.state.cliente_da_agenda = lambda _token, _calendario: google
    google.falhar = True
    cliente = TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"})

    resposta = cliente.post("/api/v1/calendario/sincronizar", json={"access_token": "x"})

    assert resposta.status_code == 200
    assert resposta.json()["perguntas"] == [f"Cancelar a publicação {ident}?"]
    assert "503" in resposta.json()["falha"]


def test_r12_27_falha_sem_nada_a_devolver_continua_502(app: FastAPI) -> None:
    google = Agenda()
    with Session(app.state.engine) as session:
        session.add(Setting(key="google_calendar_id", value="agenda"))
        session.add(
            Appointment(
                kind="outro",
                title="Gravar",
                starts_at=HORARIO,
                ends_at=HORARIO + timedelta(hours=1),
            )
        )
        session.commit()
    app.state.cliente_da_agenda = lambda _token, _calendario: google
    google.falhar = True
    cliente = TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"})

    resposta = cliente.post("/api/v1/calendario/sincronizar", json={"access_token": "x"})

    assert resposta.status_code == 502

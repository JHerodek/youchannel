"""Resposta perdida na inserção não duplica o evento: id determinístico (R12-22, RF-31)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from sqlalchemy import select
from sqlalchemy.orm import Session

from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import Account, Appointment, CalendarLink, Item, Publication
from youchannel_engine.main import create_app
from youchannel_engine.publishers.google_calendar import ErroDaAgenda, ErroHttpDaAgenda
from youchannel_engine.scheduler.calendar_sync.api import ClienteDaAgenda
from youchannel_engine.scheduler.calendar_sync.fake import AgendaFalsaDoGoogle
from youchannel_engine.scheduler.calendar_sync.sync import Resultado, sincronizar

AGORA = datetime(2026, 12, 17, 12, 0, tzinfo=UTC)
HORARIO = datetime(2026, 12, 20, 14, 0, tzinfo=UTC)


class Agenda(AgendaFalsaDoGoogle):
    """Anota os corpos do POST; com `perder_resposta`, o evento é criado e a resposta some."""

    def __init__(self) -> None:
        super().__init__(AGORA)
        self.posts: list[dict[str, Any]] = []
        self.perder_resposta = False

    def inserir(self, corpo: dict[str, Any]) -> dict[str, Any]:
        self.posts.append(corpo)
        evento = super().inserir(corpo)
        if self.perder_resposta:
            self.perder_resposta = False
            raise ErroDaAgenda("timeout")
        return evento


@pytest.fixture
def app(tmp_path: Path) -> Iterator[FastAPI]:
    migrate_database(tmp_path / "dados")
    aplicacao = create_app(Settings(port=8765, session_token="t", data_dir=tmp_path / "dados"))
    yield aplicacao
    aplicacao.state.engine.dispose()


def _ciclo(app: FastAPI, google: Agenda) -> Resultado:
    with Session(app.state.engine) as session:
        return sincronizar(session, google, AGORA)


def _compromisso(app: FastAPI, titulo: str = "Gravar") -> int:
    with Session(app.state.engine) as session:
        compromisso = Appointment(
            kind="outro",
            title=titulo,
            starts_at=HORARIO,
            ends_at=HORARIO.replace(hour=15),
            updated_at=datetime(2026, 12, 1, tzinfo=UTC),
        )
        session.add(compromisso)
        session.commit()
        return compromisso.id


def _publicacao(app: FastAPI) -> None:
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
                updated_at=datetime(2026, 12, 1, tzinfo=UTC),
            )
        )
        session.commit()


def _vinculos(app: FastAPI) -> list[str]:
    with Session(app.state.engine) as session:
        return [link.google_event_id for link in session.scalars(select(CalendarLink))]


def _perder(app: FastAPI, google: Agenda) -> None:
    google.perder_resposta = True
    with pytest.raises(ErroDaAgenda):
        _ciclo(app, google)
    assert _vinculos(app) == []


def test_r12_22_insercao_envia_id_estavel_por_registro(app: FastAPI) -> None:
    _compromisso(app, "Um")
    _compromisso(app, "Dois")
    primeira, segunda = Agenda(), Agenda()
    _ciclo(app, primeira)
    with Session(app.state.engine) as session:
        for link in session.scalars(select(CalendarLink)):
            session.delete(link)
        session.commit()
    _ciclo(app, segunda)

    ids = [corpo["id"] for corpo in primeira.posts]
    assert ids == [corpo["id"] for corpo in segunda.posts]
    assert len(set(ids)) == 2
    for evento_id in ids:
        assert 5 <= len(evento_id) <= 1024
        assert set(evento_id) <= set("0123456789abcdefghijklmnopqrstuv")


@pytest.mark.parametrize("tipo", ["compromisso", "publicacao"])
def test_r12_22_resposta_perdida_vincula_sem_duplicar(app: FastAPI, tipo: str) -> None:
    google = Agenda()
    _compromisso(app) if tipo == "compromisso" else _publicacao(app)
    _perder(app, google)

    _ciclo(app, google)

    (evento_id,) = google.eventos_ativos()
    assert _vinculos(app) == [evento_id]
    # A repetição leva o mesmo id (o Google responde 409) e não há POST além dela.
    assert [corpo["id"] for corpo in google.posts] == [evento_id, evento_id]

    _ciclo(app, google)
    _ciclo(app, google)
    assert list(google.eventos_ativos()) == [evento_id]
    assert len(google.posts) == 2


def test_r12_22_cancelar_antes_de_vincular_apaga_o_orfao(app: FastAPI) -> None:
    google = Agenda()
    ident = _compromisso(app)
    _perder(app, google)
    with Session(app.state.engine) as session:
        compromisso = session.get(Appointment, ident)
        assert compromisso is not None
        compromisso.state = "cancelado"
        session.commit()

    _ciclo(app, google)

    assert google.eventos_ativos() == {}
    assert _vinculos(app) == []


def test_r12_22_evento_de_publicacao_apagado_e_recriado_com_novo_id(app: FastAPI) -> None:
    google = Agenda()
    _publicacao(app)
    _ciclo(app, google)
    (antigo,) = google.eventos_ativos()

    google.apagar_no_google(antigo)
    resultado = _ciclo(app, google)

    (novo,) = google.eventos_ativos()
    assert novo != antigo
    assert _vinculos(app) == [novo]
    assert resultado.perguntas


def test_r12_22_cliente_busca_o_evento_pelo_id() -> None:
    chamadas: list[tuple[str, str]] = []

    def http(metodo: str, url: str, cabecalhos: dict[str, str], corpo: Any) -> dict[str, Any]:
        chamadas.append((metodo, url))
        raise ErroHttpDaAgenda(404)

    with pytest.raises(ErroHttpDaAgenda):
        ClienteDaAgenda(http, "t", "agenda@x").obter("abc12")

    assert chamadas == [
        ("GET", "https://www.googleapis.com/calendar/v3/calendars/agenda%40x/events/abc12")
    ]

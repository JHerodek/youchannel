"""Resposta perdida na inserção: a leitura resgata o vínculo pelo id calculado (R12-24, RN-19)."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from sqlalchemy.orm import Session
from test_r12_22_agenda_id_deterministico import (
    HORARIO,
    Agenda,
    _ciclo,
    _compromisso,
    _perder,
    _publicacao,
    _vinculos,
    app,
)

from youchannel_engine.db.models import Appointment, Publication, Setting
from youchannel_engine.scheduler.calendar_sync.sync import CHAVE_SYNC_TOKEN, _id_do_evento

__all__ = ["app"]


class AgendaReal(Agenda):
    """Como o Google, o cancelado na listagem incremental só traz o id e o status."""

    def listar(self, sync_token: str | None) -> tuple[list[dict[str, Any]], str]:
        eventos, token = super().listar(sync_token)
        return [
            {"id": e["id"], "status": "cancelled"} if e["status"] == "cancelled" else e
            for e in eventos
        ], token


def _gravar_token_atual(app: FastAPI, google: AgendaReal) -> None:
    _eventos, token = google.listar(None)
    with Session(app.state.engine) as session:
        session.add(Setting(key=CHAVE_SYNC_TOKEN, value=token))
        session.commit()


def _ler_compromisso(app: FastAPI, ident: int) -> Appointment:
    with Session(app.state.engine) as session:
        compromisso = session.get(Appointment, ident)
        assert compromisso is not None
        return compromisso


def test_r12_24_edicao_remota_apos_resposta_perdida_vale(app: FastAPI) -> None:
    google = AgendaReal()
    ident = _compromisso(app)
    _perder(app, google)
    (evento_id,) = google.eventos_ativos()
    google.editar_no_google(evento_id, summary="Editado no Google")

    _ciclo(app, google)

    assert _ler_compromisso(app, ident).title == "Editado no Google"
    assert google.evento(evento_id)["summary"] == "Editado no Google"
    assert _vinculos(app) == [evento_id]


@pytest.mark.parametrize("versao", [0, 2])
def test_r12_24_exclusao_remota_cancela_e_nao_recria(app: FastAPI, versao: int) -> None:
    google = AgendaReal()
    ident = _compromisso(app)
    # Ids de versões anteriores já ocupados por eventos apagados: o perdido leva a versão seguinte.
    for anterior in range(versao):
        google.inserir({"id": _id_do_evento(f"compromisso:{ident}", anterior)})
        google.apagar_no_google(_id_do_evento(f"compromisso:{ident}", anterior))
    # As exclusões anteriores já ficaram atrás do syncToken: a listagem completa as traria de
    # novo, e o resgate as leria como a exclusão deste compromisso (R12-34).
    _gravar_token_atual(app, google)
    _perder(app, google)
    (evento_id,) = google.eventos_ativos()
    assert evento_id == _id_do_evento(f"compromisso:{ident}", versao)
    google.apagar_no_google(evento_id)
    posts = len(google.posts)

    _ciclo(app, google)
    _ciclo(app, google)

    assert _ler_compromisso(app, ident).state == "cancelado"
    assert google.eventos_ativos() == {}
    assert len(google.posts) == posts
    assert _vinculos(app) == []


def test_r12_24_horario_movido_no_google_reagenda_a_publicacao(app: FastAPI) -> None:
    google = AgendaReal()
    _publicacao(app)
    _perder(app, google)
    (evento_id,) = google.eventos_ativos()
    novo = HORARIO + timedelta(days=1)
    google.editar_no_google(
        evento_id,
        start={"dateTime": novo.isoformat()},
        end={"dateTime": (novo + timedelta(minutes=30)).isoformat()},
    )

    _ciclo(app, google)

    with Session(app.state.engine) as session:
        publicacao = session.get(Publication, 1)
        assert publicacao is not None
        assert publicacao.scheduled_for == novo
    assert google.evento(evento_id)["start"]["dateTime"] == novo.isoformat()
    assert _vinculos(app) == [evento_id]


def test_r12_24_evento_com_outro_id_e_ignorado(app: FastAPI) -> None:
    google = AgendaReal()
    ident = _compromisso(app)
    google.inserir(
        {
            "id": "copia",
            "summary": "Gravar",
            "start": {"dateTime": HORARIO.isoformat()},
            "end": {"dateTime": HORARIO.replace(hour=15).isoformat()},
            "extendedProperties": {"private": {"youchannel_id": f"compromisso:{ident}"}},
        }
    )
    google.editar_no_google("copia", summary="Outro título")

    _ciclo(app, google)

    assert _ler_compromisso(app, ident).title == "Gravar"
    (vinculado,) = _vinculos(app)
    assert vinculado == _id_do_evento(f"compromisso:{ident}", 0)

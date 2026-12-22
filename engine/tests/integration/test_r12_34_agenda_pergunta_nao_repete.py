"""A pergunta "Cancelar a publicação?" não se repete após uma listagem completa (R12-34, RN-19).

O cliente real pede `showDeleted=true`: a listagem completa traz de novo o evento já tratado.
"""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from test_r12_27_agenda_perguntas_nao_se_perdem import (
    TOKEN,
    Agenda,
    _ciclo,
    _excluir_no_google,
    _publicacao,
    app,
)

from youchannel_engine.db.models import Setting
from youchannel_engine.publishers.google_calendar import ErroHttpDaAgenda
from youchannel_engine.scheduler.calendar_sync.sync import CHAVE_SYNC_TOKEN

__all__ = ["app"]


def _descartar_token(app: FastAPI, google: Agenda, motivo: str) -> None:
    if motivo == "410":
        google.token_expirado = True
        return
    with Session(app.state.engine) as session:
        registro = session.get(Setting, CHAVE_SYNC_TOKEN)
        assert registro is not None
        session.delete(registro)
        session.commit()


def test_r12_34_fake_devolve_cancelados_na_listagem_completa() -> None:
    google = Agenda()
    google.inserir({"id": "apagado"})
    google.apagar_no_google("apagado")

    eventos, _token = google.listar(None)

    assert [(e["id"], e["status"]) for e in eventos] == [("apagado", "cancelled")]


@pytest.mark.parametrize("motivo", ["410", "troca de modo"])
def test_r12_34_pergunta_nao_repete_apos_listagem_completa(app: FastAPI, motivo: str) -> None:
    google = Agenda()
    ident = _excluir_no_google(app, google)
    google.falhar = True
    assert _ciclo(app, google, 5).perguntas == [f"Cancelar a publicação {ident}?"]
    _descartar_token(app, google, motivo)

    # Envio ainda falhando e sem nada a avisar: o erro propaga, sem repetir a pergunta.
    with pytest.raises(ErroHttpDaAgenda):
        _ciclo(app, google, 10)
    google.falhar = False
    seguinte = _ciclo(app, google, 15)

    assert seguinte.perguntas == []
    assert len(google.eventos_ativos()) == 1


def test_r12_34_apagar_o_evento_recriado_pergunta_de_novo(app: FastAPI) -> None:
    google = Agenda()
    ident = _excluir_no_google(app, google)
    _ciclo(app, google, 5)
    (recriado,) = google.eventos_ativos()
    google.apagar_no_google(recriado)

    assert _ciclo(app, google, 10).perguntas == [f"Cancelar a publicação {ident}?"]


def test_r12_34_resposta_perdida_e_exclusao_perguntam_uma_vez_so(app: FastAPI) -> None:
    class RespostaPerdida(Agenda):
        perder = True

        def inserir(self, corpo: dict[str, object]) -> dict[str, object]:
            evento = super().inserir(corpo)
            if self.perder:
                self.perder = False
                raise ErroHttpDaAgenda(503)
            return evento

    google = RespostaPerdida()
    ident = _publicacao(app, "agendado")
    with pytest.raises(ErroHttpDaAgenda):
        _ciclo(app, google)
    (evento_id,) = google.eventos_ativos()
    google.apagar_no_google(evento_id)
    google.falhar = True
    assert _ciclo(app, google, 5).perguntas == [f"Cancelar a publicação {ident}?"]
    google.falhar = False
    google.token_expirado = True

    assert _ciclo(app, google, 10).perguntas == []


def test_r12_34_agenda_recriada_esquece_os_eventos_tratados(app: FastAPI) -> None:
    google = Agenda()
    _excluir_no_google(app, google)
    with Session(app.state.engine) as session:
        session.add(Setting(key="google_calendar_id", value="antiga"))
        session.add(Setting(key="google_calendar_missing", value="1"))
        session.commit()
    _ciclo(app, google, 5)
    with Session(app.state.engine) as session:
        assert session.get(Setting, "google_calendar_deleted_events") is not None

    sumida = Agenda()
    sumida.agenda_sumiu = True
    app.state.cliente_da_agenda = lambda _token, _agenda: sumida
    app.state.criar_agenda = lambda _token: "nova"
    cliente = TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"})
    resposta = cliente.post("/api/v1/calendario/agenda", json={"access_token": "t"})
    assert resposta.status_code == 201

    with Session(app.state.engine) as session:
        assert session.get(Setting, "google_calendar_deleted_events") is None

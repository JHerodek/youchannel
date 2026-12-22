"""Sincronização bidirecional com a agenda "YouChannel" (RF-31, RN-19, F6-1-T06).

A agenda do Google é uma `AgendaFalsaDoGoogle` em memória: nenhuma chamada real de rede.
Os cenários chamam `sincronizar` direto, com `agora` explícito, para que o tempo seja
determinístico. A rota é testada à parte.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import (
    Account,
    Appointment,
    CalendarLink,
    Item,
    Job,
    Publication,
    Setting,
)
from youchannel_engine.jobs.queue import JobQueue
from youchannel_engine.main import create_app
from youchannel_engine.publishers.google_calendar import ErroDaAgenda, ErroHttpDaAgenda
from youchannel_engine.scheduler.calendar_sync import sync as modulo_sync
from youchannel_engine.scheduler.calendar_sync.api import ClienteDaAgenda
from youchannel_engine.scheduler.calendar_sync.fake import AgendaFalsaDoGoogle
from youchannel_engine.scheduler.calendar_sync.sync import CHAVE_SYNC_TOKEN, sincronizar
from youchannel_engine.scheduler.dispatch import enfileira_vencidas

TOKEN = "token-de-teste-da-sessao"
TOKEN_DO_GOOGLE = "ya29.token-do-google-nao-pode-ser-gravado"
ID_DA_AGENDA = "agenda-youchannel-de-teste"


@pytest.fixture
def app(tmp_path: Path) -> Iterator[FastAPI]:
    migrate_database(tmp_path / "dados")
    aplicacao = create_app(Settings(port=8765, session_token=TOKEN, data_dir=tmp_path / "dados"))
    yield aplicacao
    aplicacao.state.engine.dispose()


@pytest.fixture
def google() -> AgendaFalsaDoGoogle:
    return AgendaFalsaDoGoogle(datetime(2026, 12, 17, 12, 0, tzinfo=UTC))


def _sessao(app: FastAPI) -> Session:
    return Session(app.state.engine)


def _ciclo(app: FastAPI, google: AgendaFalsaDoGoogle, agora: datetime, modo: str = "tudo") -> Any:
    with _sessao(app) as session:
        return sincronizar(session, google, agora, modo)


def _compromisso(app: FastAPI, titulo: str, atualizado: datetime) -> int:
    with _sessao(app) as session:
        compromisso = Appointment(
            kind="reuniao",
            title=titulo,
            starts_at=datetime(2026, 12, 18, 14, 0, tzinfo=UTC),
            ends_at=datetime(2026, 12, 18, 15, 0, tzinfo=UTC),
            state="ativo",
            created_at=atualizado,
            updated_at=atualizado,
        )
        session.add(compromisso)
        session.commit()
        return compromisso.id


def _publicacao(app: FastAPI, agendada: datetime, estado: str) -> int:
    with _sessao(app) as session:
        item = Item(source_path="/videos/corte-maio.mp4", file_hash="a" * 64, state="pronto")
        conta = Account(
            network="youtube",
            display_name="Canal de teste",
            external_id="UC-teste",
            state="conectada",
        )
        session.add_all([item, conta])
        session.flush()
        publicacao = Publication(
            item_id=item.id,
            account_id=conta.id,
            network="youtube",
            scheduled_for=agendada,
            state=estado,
            updated_at=datetime(2026, 12, 17, 9, 0, tzinfo=UTC),
        )
        session.add(publicacao)
        session.commit()
        return publicacao.id


def _link_da_publicacao(app: FastAPI, publicacao_id: int) -> CalendarLink | None:
    with _sessao(app) as session:
        return session.scalar(
            select(CalendarLink).where(CalendarLink.publication_id == publicacao_id)
        )


def _evento_de_publicacao(google: AgendaFalsaDoGoogle, publicacao_id: int) -> dict[str, Any]:
    for evento in google.eventos_ativos().values():
        propriedades = evento.get("extendedProperties", {}).get("private", {})
        if propriedades.get("youchannel_id") == f"publicacao:{publicacao_id}":
            return evento
    raise AssertionError(f"Sem evento ativo para a publicação {publicacao_id}")


def _horario(dia_hora: str) -> dict[str, str]:
    return {"dateTime": dia_hora, "timeZone": "UTC"}


def test_rf31_sincroniza_nas_duas_direcoes(app: FastAPI, google: AgendaFalsaDoGoogle) -> None:
    compromisso_id = _compromisso(
        app, "Reunião com a equipe", datetime(2026, 12, 17, 9, 0, tzinfo=UTC)
    )

    primeiro = _ciclo(app, google, datetime(2026, 12, 17, 11, 0, tzinfo=UTC))
    assert primeiro.enviados == 1
    evento_enviado = next(iter(google.eventos_ativos().values()))
    assert evento_enviado["summary"] == "Reunião com a equipe"
    assert evento_enviado["extendedProperties"]["private"]["youchannel_id"] == (
        f"compromisso:{compromisso_id}"
    )

    # Pessoa cria um evento direto no Google, sem a marca do app: vira compromisso local.
    google.inserir(
        {
            "summary": "Almoço criado no Google",
            "start": _horario("2026-12-19T12:00:00Z"),
            "end": _horario("2026-12-19T13:00:00Z"),
        }
    )
    segundo = _ciclo(app, google, datetime(2026, 12, 17, 13, 0, tzinfo=UTC))
    assert segundo.recebidos == 1
    with _sessao(app) as session:
        criado = session.scalar(
            select(Appointment).where(Appointment.title == "Almoço criado no Google")
        )
        assert criado is not None
        assert criado.kind == "outro"
    marcado = [
        e for e in google.eventos_ativos().values() if e["summary"] == "Almoço criado no Google"
    ][0]
    assert marcado["extendedProperties"]["private"]["youchannel_id"].startswith("compromisso:")

    # Sem nenhuma mudança, o ciclo seguinte não envia nem recebe nada (sem eco).
    terceiro = _ciclo(app, google, datetime(2026, 12, 17, 14, 0, tzinfo=UTC))
    assert (terceiro.enviados, terceiro.recebidos) == (0, 0)


def test_rn19_conflito_ultima_edicao(app: FastAPI, google: AgendaFalsaDoGoogle) -> None:
    mais_recente_aqui = _compromisso(app, "Pauta", datetime(2026, 12, 17, 9, 0, tzinfo=UTC))
    mais_recente_no_google = _compromisso(app, "Visita", datetime(2026, 12, 17, 9, 0, tzinfo=UTC))
    _ciclo(app, google, datetime(2026, 12, 17, 11, 0, tzinfo=UTC))
    ids_no_google = {e["summary"]: e["id"] for e in google.eventos_ativos().values()}

    # Google é editado às 12:xx; aqui, a edição é de 12:30 (mais recente): o app vence.
    google.editar_no_google(ids_no_google["Pauta"], summary="Pauta editada no Google")
    with _sessao(app) as session:
        compromisso = session.get(Appointment, mais_recente_aqui)
        assert compromisso is not None
        compromisso.title = "Pauta editada aqui"
        compromisso.updated_at = datetime(2026, 12, 17, 12, 30, tzinfo=UTC)
        session.commit()

    # Aqui é antigo (09:00) e o Google é mais novo: o Google vence.
    google.editar_no_google(ids_no_google["Visita"], summary="Visita editada no Google")
    _ciclo(app, google, datetime(2026, 12, 17, 12, 40, tzinfo=UTC))

    assert google.evento(ids_no_google["Pauta"])["summary"] == "Pauta editada aqui"
    with _sessao(app) as session:
        visita = session.get(Appointment, mais_recente_no_google)
        assert visita is not None
        assert visita.title == "Visita editada no Google"


def test_rn19_mover_evento_reagenda(app: FastAPI, google: AgendaFalsaDoGoogle) -> None:
    publicacao_id = _publicacao(app, datetime(2026, 12, 20, 10, 0, tzinfo=UTC), "agendado")
    _ciclo(app, google, datetime(2026, 12, 17, 11, 0, tzinfo=UTC))
    evento = _evento_de_publicacao(google, publicacao_id)

    google.editar_no_google(
        evento["id"],
        start=_horario("2026-12-21T18:00:00Z"),
        end=_horario("2026-12-21T18:30:00Z"),
    )
    resultado = _ciclo(app, google, datetime(2026, 12, 17, 12, 0, tzinfo=UTC))

    assert resultado.avisos == []
    with _sessao(app) as session:
        publicacao = session.get(Publication, publicacao_id)
        assert publicacao is not None
        assert publicacao.scheduled_for == datetime(2026, 12, 21, 18, 0, tzinfo=UTC)


def test_rn19_mover_evento_de_atrasado_volta_a_agendado(
    app: FastAPI, google: AgendaFalsaDoGoogle
) -> None:
    publicacao_id = _publicacao(app, datetime(2026, 12, 20, 10, 0, tzinfo=UTC), "atrasado")
    _ciclo(app, google, datetime(2026, 12, 17, 11, 0, tzinfo=UTC))
    evento = _evento_de_publicacao(google, publicacao_id)

    google.editar_no_google(
        evento["id"],
        start=_horario("2026-12-21T18:00:00Z"),
        end=_horario("2026-12-21T18:30:00Z"),
    )
    _ciclo(app, google, datetime(2026, 12, 17, 12, 0, tzinfo=UTC))

    with _sessao(app) as session:
        publicacao = session.get(Publication, publicacao_id)
        assert publicacao is not None
        assert publicacao.scheduled_for == datetime(2026, 12, 21, 18, 0, tzinfo=UTC)
        assert publicacao.state == "agendado"


def test_rn19_mover_evento_de_aguardando_quota_cancela_o_job_pendente(
    app: FastAPI, google: AgendaFalsaDoGoogle
) -> None:
    publicacao_id = _publicacao(app, datetime(2026, 12, 20, 10, 0, tzinfo=UTC), "aguardando_quota")
    with _sessao(app) as session:
        session.add(
            Job(
                kind="publicar",
                state="aguardando_quota",
                payload={"publication_id": publicacao_id},
                next_run_at=datetime(2026, 12, 20, 10, 0, tzinfo=UTC),
            )
        )
        session.commit()
    _ciclo(app, google, datetime(2026, 12, 17, 11, 0, tzinfo=UTC))
    evento = _evento_de_publicacao(google, publicacao_id)

    google.editar_no_google(
        evento["id"],
        start=_horario("2026-12-21T18:00:00Z"),
        end=_horario("2026-12-21T18:30:00Z"),
    )
    _ciclo(app, google, datetime(2026, 12, 17, 12, 0, tzinfo=UTC))

    with _sessao(app) as session:
        publicacao = session.get(Publication, publicacao_id)
        assert publicacao is not None
        assert publicacao.state == "agendado"
        job = session.scalars(select(Job)).one()
        assert job.state == "cancelado"


def test_rn19_edicao_local_mais_recente_vence_a_do_google_na_publicacao(
    app: FastAPI, google: AgendaFalsaDoGoogle
) -> None:
    publicacao_id = _publicacao(app, datetime(2026, 12, 20, 10, 0, tzinfo=UTC), "agendado")
    _ciclo(app, google, datetime(2026, 12, 17, 11, 0, tzinfo=UTC))
    evento = _evento_de_publicacao(google, publicacao_id)

    # Google editado às 12:01; aqui a edição é de 12:30 (mais recente): o app vence.
    google.editar_no_google(
        evento["id"],
        start=_horario("2026-12-21T18:00:00Z"),
        end=_horario("2026-12-21T18:30:00Z"),
    )
    with _sessao(app) as session:
        publicacao = session.get(Publication, publicacao_id)
        assert publicacao is not None
        publicacao.scheduled_for = datetime(2026, 12, 22, 9, 0, tzinfo=UTC)
        publicacao.updated_at = datetime(2026, 12, 17, 12, 30, tzinfo=UTC)
        session.commit()
    _ciclo(app, google, datetime(2026, 12, 17, 12, 40, tzinfo=UTC))

    with _sessao(app) as session:
        publicacao = session.get(Publication, publicacao_id)
        assert publicacao is not None
        assert publicacao.scheduled_for == datetime(2026, 12, 22, 9, 0, tzinfo=UTC)
    assert _evento_de_publicacao(google, publicacao_id)["start"]["dateTime"].startswith(
        "2026-12-22T09:00"
    )


def test_rn19_mover_publicacao_ja_enviada_volta_e_avisa(
    app: FastAPI, google: AgendaFalsaDoGoogle
) -> None:
    publicacao_id = _publicacao(app, datetime(2026, 12, 20, 10, 0, tzinfo=UTC), "publicado")
    _ciclo(app, google, datetime(2026, 12, 17, 11, 0, tzinfo=UTC))
    evento = _evento_de_publicacao(google, publicacao_id)

    google.editar_no_google(
        evento["id"],
        start=_horario("2026-12-21T18:00:00Z"),
        end=_horario("2026-12-21T18:30:00Z"),
    )
    resultado = _ciclo(app, google, datetime(2026, 12, 17, 12, 0, tzinfo=UTC))

    assert len(resultado.avisos) == 1
    with _sessao(app) as session:
        publicacao = session.get(Publication, publicacao_id)
        assert publicacao is not None
        assert publicacao.scheduled_for == datetime(2026, 12, 20, 10, 0, tzinfo=UTC)
    # O horário original volta ao Google.
    assert _evento_de_publicacao(google, publicacao_id)["start"]["dateTime"].startswith(
        "2026-12-20T10:00"
    )


def test_rn19_apagar_evento_pergunta(app: FastAPI, google: AgendaFalsaDoGoogle) -> None:
    publicacao_id = _publicacao(app, datetime(2026, 12, 20, 10, 0, tzinfo=UTC), "agendado")
    _ciclo(app, google, datetime(2026, 12, 17, 11, 0, tzinfo=UTC))
    evento = _evento_de_publicacao(google, publicacao_id)

    google.apagar_no_google(evento["id"])
    resultado = _ciclo(app, google, datetime(2026, 12, 17, 12, 0, tzinfo=UTC))

    assert resultado.perguntas == [f"Cancelar a publicação {publicacao_id}?"]
    with _sessao(app) as session:
        publicacao = session.get(Publication, publicacao_id)
        assert publicacao is not None
        assert publicacao.state == "agendado"  # não cancela sozinho (RN-19)
    # O evento volta a existir até a pessoa responder.
    assert _evento_de_publicacao(google, publicacao_id)["id"] != evento["id"]


def test_rn19_so_agenda_youchannel(monkeypatch: pytest.MonkeyPatch) -> None:
    chamadas: list[str] = []

    def http_gravado(
        metodo: str, url: str, cabecalhos: dict[str, str], corpo: dict[str, Any] | None
    ) -> dict[str, Any]:
        chamadas.append(url)
        return {"items": [], "nextSyncToken": "7"}

    cliente = ClienteDaAgenda(http_gravado, TOKEN_DO_GOOGLE, ID_DA_AGENDA)
    cliente.listar(None)
    cliente.listar("5")

    assert len(chamadas) == 2
    for url in chamadas:
        assert f"/calendars/{ID_DA_AGENDA}/events" in url
        assert "primary" not in url
    assert "showDeleted=true" in chamadas[1] and "syncToken=5" in chamadas[1]


def test_rn19_token_expirado_refaz_a_listagem(app: FastAPI, google: AgendaFalsaDoGoogle) -> None:
    compromisso_id = _compromisso(app, "Diária", datetime(2026, 12, 17, 9, 0, tzinfo=UTC))
    _ciclo(app, google, datetime(2026, 12, 17, 11, 0, tzinfo=UTC))
    google.token_expirado = True

    resultado = _ciclo(app, google, datetime(2026, 12, 17, 12, 0, tzinfo=UTC))

    assert resultado.agenda_ausente is False
    with _sessao(app) as session:
        assert session.get(Appointment, compromisso_id) is not None
        novo_token = session.get(Setting, CHAVE_SYNC_TOKEN)
        assert novo_token is not None


def test_rf31_agenda_apagada_no_google_marca_ausente_sem_mudar_nada(
    app: FastAPI, google: AgendaFalsaDoGoogle
) -> None:
    compromisso_id = _compromisso(app, "Antes", datetime(2026, 12, 17, 9, 0, tzinfo=UTC))
    google.agenda_sumiu = True

    resultado = _ciclo(app, google, datetime(2026, 12, 17, 12, 0, tzinfo=UTC))

    assert resultado.agenda_ausente is True
    assert resultado.enviados == 0
    with _sessao(app) as session:
        assert session.get(Appointment, compromisso_id) is not None
        assert session.scalar(select(CalendarLink)) is None


def test_rf31_falha_de_rede_nao_grava_o_token(app: FastAPI) -> None:
    class AgendaComErro(AgendaFalsaDoGoogle):
        def listar(self, sync_token: str | None) -> tuple[list[dict[str, Any]], str]:
            raise ErroHttpDaAgenda(503)

    with _sessao(app) as session:
        with pytest.raises(ErroDaAgenda):
            sincronizar(session, AgendaComErro(), datetime(2026, 12, 17, 12, 0, tzinfo=UTC))
    with _sessao(app) as session:
        assert session.get(Setting, CHAVE_SYNC_TOKEN) is None


def test_rf31_modo_publicacoes_nao_envia_compromissos(
    app: FastAPI, google: AgendaFalsaDoGoogle
) -> None:
    _compromisso(app, "Só no app", datetime(2026, 12, 17, 9, 0, tzinfo=UTC))
    _publicacao(app, datetime(2026, 12, 20, 10, 0, tzinfo=UTC), "agendado")

    resultado = _ciclo(app, google, datetime(2026, 12, 17, 11, 0, tzinfo=UTC), "publicacoes")

    assert resultado.enviados == 1
    assert [e["summary"] for e in google.eventos_ativos().values()] == [
        "Publicação youtube: corte-maio"
    ]


def test_rf31_rota_exige_agenda_criada(app: FastAPI) -> None:
    cliente = TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"})
    resposta = cliente.post(
        "/api/v1/calendario/sincronizar", json={"access_token": TOKEN_DO_GOOGLE}
    )
    assert resposta.status_code == 409


def test_rf31_rota_sincroniza_e_nao_grava_o_token(
    app: FastAPI, google: AgendaFalsaDoGoogle
) -> None:
    with _sessao(app) as session:
        session.add(Setting(key="google_calendar_id", value=ID_DA_AGENDA))
        session.commit()
    _compromisso(app, "Pela rota", datetime(2026, 12, 17, 9, 0, tzinfo=UTC))
    app.state.cliente_da_agenda = lambda _token, _calendario: google
    cliente = TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"})

    resposta = cliente.post(
        "/api/v1/calendario/sincronizar", json={"access_token": TOKEN_DO_GOOGLE}
    )

    assert resposta.status_code == 200
    corpo = resposta.json()
    assert corpo["enviados"] == 1
    assert corpo["agenda_ausente"] is False
    with _sessao(app) as session:
        gravados = " ".join(s.value for s in session.scalars(select(Setting)))
    assert TOKEN_DO_GOOGLE not in gravados


class _AgendaQueVigiaOLock:
    """Delega à agenda falsa e, a cada chamada de rede, tenta tomar o lock de escrita do SQLite."""

    def __init__(self, google: AgendaFalsaDoGoogle, caminho_do_banco: Path) -> None:
        self._google = google
        self._caminho = caminho_do_banco
        self.chamadas = 0
        self.com_lock: list[str] = []

    def _confere(self, nome: str) -> None:
        self.chamadas += 1
        outra = sqlite3.connect(self._caminho, timeout=0.05, isolation_level=None)
        try:
            outra.execute("BEGIN IMMEDIATE")
            outra.execute("ROLLBACK")
        except sqlite3.OperationalError:
            self.com_lock.append(nome)
        finally:
            outra.close()

    def listar(self, sync_token: str | None) -> tuple[list[dict[str, Any]], str]:
        self._confere("listar")
        return self._google.listar(sync_token)

    def inserir(self, corpo: dict[str, Any]) -> dict[str, Any]:
        self._confere("inserir")
        return self._google.inserir(corpo)

    def obter(self, evento_id: str) -> dict[str, Any]:
        self._confere("obter")
        return self._google.obter(evento_id)

    def atualizar(self, evento_id: str, corpo: dict[str, Any]) -> dict[str, Any]:
        self._confere("atualizar")
        return self._google.atualizar(evento_id, corpo)

    def apagar(self, evento_id: str) -> None:
        self._confere("apagar")
        self._google.apagar(evento_id)


def test_fc1_t19_chamadas_de_rede_nao_seguram_o_lock_de_escrita(
    app: FastAPI, google: AgendaFalsaDoGoogle, tmp_path: Path
) -> None:
    apagado_id = _compromisso(app, "Vai ser cancelado", datetime(2026, 12, 17, 9, 0, tzinfo=UTC))
    _ciclo(app, google, datetime(2026, 12, 17, 10, 0, tzinfo=UTC))
    with _sessao(app) as session:
        compromisso = session.get(Appointment, apagado_id)
        assert compromisso is not None
        compromisso.state = "cancelado"
        compromisso.updated_at = datetime(2026, 12, 17, 10, 30, tzinfo=UTC)
        session.commit()
    _compromisso(app, "Novo no app", datetime(2026, 12, 17, 10, 40, tzinfo=UTC))
    _publicacao(app, datetime(2026, 12, 20, 10, 0, tzinfo=UTC), "agendado")
    google.inserir(
        {
            "summary": "Criado no Google",
            "start": _horario("2026-12-18T10:00:00Z"),
            "end": _horario("2026-12-18T11:00:00Z"),
        }
    )

    vigia = _AgendaQueVigiaOLock(google, tmp_path / "dados" / "youchannel.sqlite3")
    with _sessao(app) as session:
        resultado = sincronizar(session, vigia, datetime(2026, 12, 17, 11, 0, tzinfo=UTC))

    assert vigia.chamadas >= 5
    assert vigia.com_lock == []
    assert resultado.recebidos == 1
    assert resultado.enviados == 3
    with _sessao(app) as session:
        assert session.scalar(select(Appointment).where(Appointment.title == "Criado no Google"))
        assert all(link.synced_at is not None for link in session.scalars(select(CalendarLink)))


def test_fc1_t23_falha_ao_marcar_evento_do_google_nao_duplica_na_listagem_completa(
    app: FastAPI, google: AgendaFalsaDoGoogle
) -> None:
    """O evento criado no Google ganha o ID do app num segundo passo; se ele falha, o evento
    segue sem ID e o vínculo pendente. Uma listagem completa (token expirado) o devolve de
    novo: ele tem de reconhecer o vínculo, não virar outro compromisso nem quebrar o ciclo."""
    google.inserir(
        {
            "summary": "Criado no Google",
            "start": _horario("2026-12-18T10:00:00Z"),
            "end": _horario("2026-12-18T11:00:00Z"),
        }
    )

    class FalhaAoMarcar(AgendaFalsaDoGoogle):
        def atualizar(self, evento_id: str, corpo: dict[str, Any]) -> dict[str, Any]:
            raise ErroHttpDaAgenda(503)

    falha = FalhaAoMarcar(datetime(2026, 12, 17, 12, 0, tzinfo=UTC))
    falha._eventos = google._eventos  # noqa: SLF001
    falha._alterados_em = google._alterados_em  # noqa: SLF001
    falha._sequencia = google._sequencia  # noqa: SLF001
    falha._contador = google._contador  # noqa: SLF001
    with _sessao(app) as session:
        with pytest.raises(ErroDaAgenda):
            sincronizar(session, falha, datetime(2026, 12, 17, 11, 0, tzinfo=UTC))
        session.rollback()

    with _sessao(app) as session:
        registro = session.get(Setting, CHAVE_SYNC_TOKEN)
        assert registro is not None
        registro.value = "token-velho"
        session.commit()
    google.token_expirado = True
    _ciclo(app, google, datetime(2026, 12, 17, 12, 0, tzinfo=UTC))

    with _sessao(app) as session:
        assert len(session.scalars(select(Appointment)).all()) == 1
        link = session.scalar(select(CalendarLink))
        assert link is not None and link.synced_at is not None
    marcado = google.evento("evento1")["extendedProperties"]["private"]["youchannel_id"]
    assert marcado.startswith("compromisso:")


def test_fc3_t10_tique_no_meio_do_sync_nao_deixa_enfileirada_sem_job(
    app: FastAPI, google: AgendaFalsaDoGoogle, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R3-B5: o tique marca `enfileirada` entre a leitura do sync e a gravação dele."""
    publicacao_id = _publicacao(app, datetime(2026, 12, 20, 10, 0, tzinfo=UTC), "agendado")
    _ciclo(app, google, datetime(2026, 12, 17, 11, 0, tzinfo=UTC))
    evento = _evento_de_publicacao(google, publicacao_id)
    google.editar_no_google(
        evento["id"],
        start=_horario("2026-12-21T18:00:00Z"),
        end=_horario("2026-12-21T18:30:00Z"),
    )
    original = modulo_sync._intervalo
    tiques: list[list[int]] = []

    def com_tique_no_meio(evento: dict[str, Any], fuso: str) -> Any:
        if not tiques:
            tiques.append(
                enfileira_vencidas(
                    app.state.engine,
                    JobQueue(app.state.engine),
                    datetime(2026, 12, 20, 10, 0, tzinfo=UTC),
                )
            )
        return original(evento, fuso)

    monkeypatch.setattr(modulo_sync, "_intervalo", com_tique_no_meio)

    _ciclo(app, google, datetime(2026, 12, 17, 12, 0, tzinfo=UTC))

    with _sessao(app) as session:
        publicacao = session.get(Publication, publicacao_id)
        assert publicacao is not None
        jobs_vivos = [
            job
            for job in session.scalars(select(Job).where(Job.kind == "publicar")).all()
            if job.state == "na_fila" and (job.payload or {}).get("publication_id") == publicacao_id
        ]
        if publicacao.state == "enfileirada":
            assert jobs_vivos, "publicação enfileirada sem job"
        else:
            assert publicacao.state == "agendado"
            assert not jobs_vivos


def test_fc4_t07_mover_evento_de_publicacao_falhou_reagenda(
    app: FastAPI, google: AgendaFalsaDoGoogle
) -> None:
    publicacao_id = _publicacao(app, datetime(2026, 12, 20, 10, 0, tzinfo=UTC), "falhou")
    _ciclo(app, google, datetime(2026, 12, 17, 11, 0, tzinfo=UTC))
    evento = _evento_de_publicacao(google, publicacao_id)

    google.editar_no_google(
        evento["id"],
        start=_horario("2026-12-21T18:00:00Z"),
        end=_horario("2026-12-21T18:30:00Z"),
    )
    resultado = _ciclo(app, google, datetime(2026, 12, 17, 12, 0, tzinfo=UTC))

    assert resultado.avisos == []
    with _sessao(app) as session:
        publicacao = session.get(Publication, publicacao_id)
        assert publicacao is not None
        assert publicacao.scheduled_for == datetime(2026, 12, 21, 18, 0, tzinfo=UTC)
        assert publicacao.state == "agendado"


def test_fc4_t04_mover_evento_descarta_a_sessao_de_upload_antiga(
    app: FastAPI, google: AgendaFalsaDoGoogle
) -> None:
    publicacao_id = _publicacao(app, datetime(2026, 12, 20, 10, 0, tzinfo=UTC), "falhou")
    with _sessao(app) as session:
        publicacao = session.get(Publication, publicacao_id)
        assert publicacao is not None
        publicacao.upload_url = "https://upload.example/sessao-antiga"
        session.commit()
    _ciclo(app, google, datetime(2026, 12, 17, 11, 0, tzinfo=UTC))
    evento = _evento_de_publicacao(google, publicacao_id)

    google.editar_no_google(
        evento["id"],
        start=_horario("2026-12-21T18:00:00Z"),
        end=_horario("2026-12-21T18:30:00Z"),
    )
    _ciclo(app, google, datetime(2026, 12, 17, 12, 0, tzinfo=UTC))

    with _sessao(app) as session:
        publicacao = session.get(Publication, publicacao_id)
        assert publicacao is not None
        assert publicacao.scheduled_for == datetime(2026, 12, 21, 18, 0, tzinfo=UTC)
        assert publicacao.upload_url is None


def test_r7_1_mover_evento_preserva_o_conteiner_do_instagram(
    app: FastAPI, google: AgendaFalsaDoGoogle
) -> None:
    publicacao_id = _publicacao(app, datetime(2026, 12, 20, 10, 0, tzinfo=UTC), "falhou")
    with _sessao(app) as session:
        publicacao = session.get(Publication, publicacao_id)
        assert publicacao is not None
        publicacao.upload_url = "100"
        publicacao.network = "instagram"
        session.commit()
    _ciclo(app, google, datetime(2026, 12, 17, 11, 0, tzinfo=UTC))
    evento = _evento_de_publicacao(google, publicacao_id)

    google.editar_no_google(
        evento["id"],
        start=_horario("2026-12-21T18:00:00Z"),
        end=_horario("2026-12-21T18:30:00Z"),
    )
    _ciclo(app, google, datetime(2026, 12, 17, 12, 0, tzinfo=UTC))

    with _sessao(app) as session:
        publicacao = session.get(Publication, publicacao_id)
        assert publicacao is not None
        assert publicacao.scheduled_for == datetime(2026, 12, 21, 18, 0, tzinfo=UTC)
        assert publicacao.upload_url == "100"


def _definir_fuso(app: FastAPI, fuso: str) -> None:
    with _sessao(app) as session:
        session.merge(Setting(key="timezone", value=fuso))
        session.commit()


@pytest.mark.parametrize("fuso", ["America/Sao_Paulo", "Asia/Tokyo", "Pacific/Auckland"])
def test_fc4_t07_dia_inteiro_do_google_vira_inicio_do_dia_no_fuso_do_usuario(
    app: FastAPI, google: AgendaFalsaDoGoogle, fuso: str
) -> None:
    _definir_fuso(app, fuso)
    google.inserir(
        {
            "summary": "Feriado",
            "start": {"date": "2026-12-25"},
            "end": {"date": "2026-12-26"},
        }
    )
    _ciclo(app, google, datetime(2026, 12, 17, 11, 0, tzinfo=UTC), "compromissos")

    with _sessao(app) as session:
        compromisso = session.scalars(select(Appointment)).one()
    assert compromisso.all_day is True
    local = compromisso.starts_at.replace(tzinfo=UTC).astimezone(ZoneInfo(fuso))
    assert (local.year, local.month, local.day, local.hour) == (2026, 12, 25, 0)
    fim = compromisso.ends_at.replace(tzinfo=UTC).astimezone(ZoneInfo(fuso))
    assert (fim.month, fim.day, fim.hour) == (12, 26, 0)


@pytest.mark.parametrize("fuso", ["America/Sao_Paulo", "Asia/Tokyo", "Pacific/Auckland"])
def test_fc4_t07_dia_inteiro_do_app_vai_ao_google_no_mesmo_dia(
    app: FastAPI, google: AgendaFalsaDoGoogle, fuso: str
) -> None:
    _definir_fuso(app, fuso)
    zona = ZoneInfo(fuso)
    with _sessao(app) as session:
        session.add(
            Appointment(
                kind="outro",
                title="Folga",
                all_day=True,
                starts_at=datetime(2026, 12, 25, tzinfo=zona).astimezone(UTC),
                ends_at=datetime(2026, 12, 26, tzinfo=zona).astimezone(UTC),
                state="ativo",
                created_at=datetime(2026, 12, 17, 9, 0, tzinfo=UTC),
                updated_at=datetime(2026, 12, 17, 9, 0, tzinfo=UTC),
            )
        )
        session.commit()

    _ciclo(app, google, datetime(2026, 12, 17, 11, 0, tzinfo=UTC), "compromissos")

    evento = next(iter(google.eventos_ativos().values()))
    assert evento["start"] == {"date": "2026-12-25"}
    assert evento["end"] == {"date": "2026-12-26"}


def test_r5_b4_evento_sem_duracao_e_ignorado_com_aviso(
    app: FastAPI, google: AgendaFalsaDoGoogle
) -> None:
    google.inserir(
        {
            "summary": "Sem duração",
            "start": _horario("2026-12-19T12:00:00Z"),
            "end": _horario("2026-12-19T12:00:00Z"),
        }
    )
    google.inserir(
        {
            "summary": "Evento válido",
            "start": _horario("2026-12-19T14:00:00Z"),
            "end": _horario("2026-12-19T15:00:00Z"),
        }
    )

    resultado = _ciclo(app, google, datetime(2026, 12, 17, 13, 0, tzinfo=UTC))

    assert len(resultado.avisos) == 1
    assert "Sem duração" in resultado.avisos[0]
    assert resultado.recebidos == 1
    with _sessao(app) as session:
        titulos = {c.title for c in session.scalars(select(Appointment))}
        assert titulos == {"Evento válido"}
        # O syncToken avança: o evento inválido não trava os ciclos seguintes.
        assert session.get(Setting, CHAVE_SYNC_TOKEN) is not None
    assert _ciclo(app, google, datetime(2026, 12, 17, 14, 0, tzinfo=UTC)).avisos == []


def _mudar_estado(app: FastAPI, publicacao_id: int, estado: str) -> None:
    with _sessao(app) as session:
        publicacao = session.get(Publication, publicacao_id)
        assert publicacao is not None
        publicacao.state = estado
        session.commit()


def test_r10_2_cancelar_no_app_nao_gera_pergunta_no_ciclo_seguinte(
    app: FastAPI, google: AgendaFalsaDoGoogle
) -> None:
    publicacao_id = _publicacao(app, datetime(2026, 12, 20, 10, 0, tzinfo=UTC), "agendado")
    _ciclo(app, google, datetime(2026, 12, 17, 11, 0, tzinfo=UTC))
    _mudar_estado(app, publicacao_id, "cancelado")
    _ciclo(app, google, datetime(2026, 12, 17, 12, 0, tzinfo=UTC))  # apaga o evento

    # O Google devolve a nossa própria exclusão como `cancelled`.
    resultado = _ciclo(app, google, datetime(2026, 12, 17, 13, 0, tzinfo=UTC))

    assert resultado.perguntas == []
    assert _link_da_publicacao(app, publicacao_id) is None
    assert google.eventos_ativos() == {}


def test_r10_2_evento_apagado_de_publicacao_cancelada_so_remove_o_vinculo(
    app: FastAPI, google: AgendaFalsaDoGoogle
) -> None:
    publicacao_id = _publicacao(app, datetime(2026, 12, 20, 10, 0, tzinfo=UTC), "agendado")
    _ciclo(app, google, datetime(2026, 12, 17, 11, 0, tzinfo=UTC))
    google.apagar_no_google(_evento_de_publicacao(google, publicacao_id)["id"])
    _mudar_estado(app, publicacao_id, "cancelado")

    resultado = _ciclo(app, google, datetime(2026, 12, 17, 12, 0, tzinfo=UTC))

    assert resultado.perguntas == []
    assert _link_da_publicacao(app, publicacao_id) is None
    assert google.eventos_ativos() == {}


def test_r10_2_exclusao_de_evento_antigo_nao_derruba_o_vinculo_atual(
    app: FastAPI, google: AgendaFalsaDoGoogle
) -> None:
    """A busca do vínculo considera o ID do evento: só a exclusão do evento atual pergunta."""
    publicacao_id = _publicacao(app, datetime(2026, 12, 20, 10, 0, tzinfo=UTC), "agendado")
    _ciclo(app, google, datetime(2026, 12, 17, 11, 0, tzinfo=UTC))
    atual = _evento_de_publicacao(google, publicacao_id)
    copia = google.inserir({k: v for k, v in atual.items() if k not in {"id", "etag", "status"}})
    google.apagar_no_google(copia["id"])

    resultado = _ciclo(app, google, datetime(2026, 12, 17, 12, 0, tzinfo=UTC))

    assert resultado.perguntas == []
    link = _link_da_publicacao(app, publicacao_id)
    assert link is not None and link.google_event_id == atual["id"]
    assert list(google.eventos_ativos()) == [atual["id"]]


@pytest.mark.parametrize(
    ("campos", "zera"),
    [
        (
            {
                "start": {"dateTime": "2026-12-21T14:00:00Z", "timeZone": "UTC"},
                "end": {"dateTime": "2026-12-21T15:00:00Z", "timeZone": "UTC"},
            },
            True,
        ),
        ({"summary": "Só o título mudou"}, False),
    ],
)
def test_r10_2_remarcar_no_google_zera_o_lembrete_disparado(
    app: FastAPI, google: AgendaFalsaDoGoogle, campos: dict[str, Any], zera: bool
) -> None:
    compromisso_id = _compromisso(app, "Consulta", datetime(2026, 12, 17, 9, 0, tzinfo=UTC))
    _ciclo(app, google, datetime(2026, 12, 17, 11, 0, tzinfo=UTC))
    disparado = datetime(2026, 12, 17, 11, 30, tzinfo=UTC)
    with _sessao(app) as session:
        compromisso = session.get(Appointment, compromisso_id)
        assert compromisso is not None
        compromisso.reminder_minutes = 10
        compromisso.reminder_fired_at = disparado
        session.commit()
    google.editar_no_google(next(iter(google.eventos_ativos())), **campos)

    resultado = _ciclo(app, google, datetime(2026, 12, 17, 12, 0, tzinfo=UTC))

    assert resultado.recebidos == 1
    with _sessao(app) as session:
        compromisso = session.get(Appointment, compromisso_id)
        assert compromisso is not None
        assert (compromisso.reminder_fired_at is None) is zera


def _compromisso_com_evento_recusado(
    app: FastAPI, google: AgendaFalsaDoGoogle, monkeypatch: pytest.MonkeyPatch, status: int
) -> tuple[int, int, str]:
    """A sincronizado e editado, B novo depois dele; o Google recusa atualizar o evento de A."""
    antes = datetime(2026, 12, 17, 11, 0, tzinfo=UTC)
    primeiro = _compromisso(app, "A", antes)
    _ciclo(app, google, datetime(2026, 12, 17, 12, 0, tzinfo=UTC))
    with _sessao(app) as session:
        evento_antigo = session.scalar(select(CalendarLink.google_event_id))
        assert evento_antigo is not None
        compromisso = session.get_one(Appointment, primeiro)
        compromisso.title = "A editado"
        compromisso.updated_at = datetime(2026, 12, 17, 13, 0, tzinfo=UTC)
        session.commit()
    segundo = _compromisso(app, "B", antes)
    original = google.atualizar

    def atualizar(evento_id: str, corpo: dict[str, Any]) -> dict[str, Any]:
        if evento_id == evento_antigo:
            raise ErroHttpDaAgenda(status)
        return original(evento_id, corpo)

    monkeypatch.setattr(google, "atualizar", atualizar)
    return primeiro, segundo, evento_antigo


@pytest.mark.parametrize("status", [404, 410])
def test_r12_14_evento_que_sumiu_do_google_nao_trava_o_envio(
    app: FastAPI, google: AgendaFalsaDoGoogle, monkeypatch: pytest.MonkeyPatch, status: int
) -> None:
    primeiro, segundo, evento_antigo = _compromisso_com_evento_recusado(
        app, google, monkeypatch, status
    )

    resultado = _ciclo(app, google, datetime(2026, 12, 17, 14, 0, tzinfo=UTC))

    assert resultado.enviados == 1
    assert "B" in [e["summary"] for e in google.eventos_ativos().values()]
    with _sessao(app) as session:
        vinculados = session.scalars(select(CalendarLink.appointment_id)).all()
    assert set(vinculados) == {primeiro, segundo}

    _ciclo(app, google, datetime(2026, 12, 17, 15, 0, tzinfo=UTC))

    with _sessao(app) as session:
        mantido = session.scalar(
            select(CalendarLink.google_event_id).where(CalendarLink.appointment_id == primeiro)
        )
    assert mantido == evento_antigo


@pytest.mark.parametrize("status", [401, 403, 500])
def test_r12_14_outros_erros_ao_atualizar_continuam_falhando_o_ciclo(
    app: FastAPI, google: AgendaFalsaDoGoogle, monkeypatch: pytest.MonkeyPatch, status: int
) -> None:
    primeiro, _segundo, evento_antigo = _compromisso_com_evento_recusado(
        app, google, monkeypatch, status
    )

    with pytest.raises(ErroHttpDaAgenda) as erro:
        _ciclo(app, google, datetime(2026, 12, 17, 14, 0, tzinfo=UTC))

    assert erro.value.status == status
    assert "B" not in [e["summary"] for e in google.eventos_ativos().values()]
    with _sessao(app) as session:
        vinculo = session.scalar(
            select(CalendarLink.google_event_id).where(CalendarLink.appointment_id == primeiro)
        )
    assert vinculo == evento_antigo


def _apagado_no_google_entre_a_leitura_e_o_envio(
    app: FastAPI, google: AgendaFalsaDoGoogle, monkeypatch: pytest.MonkeyPatch, status: int
) -> tuple[int, int, str]:
    """A sincronizado e editado, B novo; o evento de A é apagado logo antes da atualização."""
    antes = datetime(2026, 12, 17, 11, 0, tzinfo=UTC)
    primeiro = _compromisso(app, "A", antes)
    _ciclo(app, google, datetime(2026, 12, 17, 12, 0, tzinfo=UTC))
    with _sessao(app) as session:
        evento_antigo = session.scalar(select(CalendarLink.google_event_id))
        assert evento_antigo is not None
        compromisso = session.get_one(Appointment, primeiro)
        compromisso.title = "A editado"
        compromisso.updated_at = datetime(2026, 12, 17, 13, 0, tzinfo=UTC)
        session.commit()
    segundo = _compromisso(app, "B", antes)

    def atualizar(evento_id: str, corpo: dict[str, Any]) -> dict[str, Any]:
        google.apagar_no_google(evento_id)
        raise ErroHttpDaAgenda(status)

    monkeypatch.setattr(google, "atualizar", atualizar)
    return primeiro, segundo, evento_antigo


@pytest.mark.parametrize("status", [404, 410])
def test_r12_18_envio_recusado_mantem_o_vinculo_e_nao_recria_o_evento(
    app: FastAPI, google: AgendaFalsaDoGoogle, monkeypatch: pytest.MonkeyPatch, status: int
) -> None:
    primeiro, segundo, evento_antigo = _apagado_no_google_entre_a_leitura_e_o_envio(
        app, google, monkeypatch, status
    )

    resultado = _ciclo(app, google, datetime(2026, 12, 17, 14, 0, tzinfo=UTC))

    assert resultado.enviados == 1
    assert [e["summary"] for e in google.eventos_ativos().values()] == ["B"]
    with _sessao(app) as session:
        vinculos = dict(
            session.execute(select(CalendarLink.appointment_id, CalendarLink.google_event_id)).all()
        )
    assert set(vinculos) == {primeiro, segundo}
    assert vinculos[primeiro] == evento_antigo


@pytest.mark.parametrize("status", [404, 410])
def test_r12_18_ciclo_seguinte_cancela_o_compromisso_apagado_no_google(
    app: FastAPI, google: AgendaFalsaDoGoogle, monkeypatch: pytest.MonkeyPatch, status: int
) -> None:
    primeiro, _segundo, _evento_antigo = _apagado_no_google_entre_a_leitura_e_o_envio(
        app, google, monkeypatch, status
    )
    _ciclo(app, google, datetime(2026, 12, 17, 14, 0, tzinfo=UTC))

    _ciclo(app, google, datetime(2026, 12, 17, 15, 0, tzinfo=UTC))

    assert [e["summary"] for e in google.eventos_ativos().values()] == ["B"]
    with _sessao(app) as session:
        assert session.get_one(Appointment, primeiro).state == "cancelado"
        vinculo = session.scalar(
            select(CalendarLink).where(CalendarLink.appointment_id == primeiro)
        )
    assert vinculo is None

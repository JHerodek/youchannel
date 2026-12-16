"""Publicações agendadas na API (RF-13): listar com filtros, reagendar e cancelar."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import Account, Item, Job, Publication, PublicationAttempt
from youchannel_engine.main import create_app

TOKEN = "token-de-teste-da-sessao"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
AMANHA = datetime(2026, 12, 17, 15, 0, tzinfo=UTC)


@pytest.fixture
def app(tmp_path: Path) -> Iterator[FastAPI]:
    dados = tmp_path / "dados"
    migrate_database(dados)
    aplicacao = create_app(Settings(port=8765, session_token=TOKEN, data_dir=dados))
    yield aplicacao
    aplicacao.state.engine.dispose()


def _semeia(app: FastAPI, estados: list[tuple[str, str]]) -> list[int]:
    """Cria um item, uma conta por rede e uma publicação por (rede, estado)."""
    ids: list[int] = []
    with Session(app.state.engine) as session:
        item = Item(source_path="a.mp4", file_hash="abc", state="importado", created_at=AMANHA)
        session.add(item)
        session.flush()
        contas: dict[str, int] = {}
        for rede, _ in estados:
            if rede not in contas:
                conta = Account(
                    network=rede, display_name=rede, external_id=f"id-{rede}", state="conectada"
                )
                session.add(conta)
                session.flush()
                contas[rede] = conta.id
        for rede, estado in estados:
            publicacao = Publication(
                item_id=item.id,
                account_id=contas[rede],
                network=rede,
                state=estado,
                scheduled_for=AMANHA,
                created_at=AMANHA,
                updated_at=AMANHA,
            )
            session.add(publicacao)
            session.flush()
            ids.append(publicacao.id)
        session.commit()
    return ids


def test_rf13_lista_com_filtros(app: FastAPI) -> None:
    _semeia(app, [("youtube", "agendado"), ("instagram", "agendado"), ("youtube", "publicado")])
    cliente = TestClient(app)

    todas = cliente.get("/api/v1/publications", headers=AUTH).json()
    so_youtube = cliente.get("/api/v1/publications?network=youtube", headers=AUTH).json()
    agendadas = cliente.get("/api/v1/publications?state=agendado", headers=AUTH).json()

    assert todas["total"] == 3
    assert so_youtube["total"] == 2
    assert {p["network"] for p in so_youtube["items"]} == {"youtube"}
    assert agendadas["total"] == 2


def test_rf16_resumo_traz_nome_do_item(app: FastAPI) -> None:
    """RF-16: a notificação mostra o item; o resumo traz o nome do arquivo de origem."""
    _semeia(app, [("youtube", "falhou")])
    cliente = TestClient(app)

    corpo = cliente.get("/api/v1/publications", headers=AUTH).json()

    assert corpo["items"][0]["item_name"] == "a.mp4"


def test_rf13_reagenda_e_grava_em_utc(app: FastAPI) -> None:
    (publicacao_id,) = _semeia(app, [("tiktok", "agendado")])
    novo = datetime(2026, 12, 18, 14, 0, tzinfo=timezone(timedelta(hours=-3)))

    resposta = TestClient(app).post(
        f"/api/v1/publications/{publicacao_id}/reagendar",
        json={"scheduled_for": novo.isoformat()},
        headers=AUTH,
    )

    assert resposta.status_code == 200
    assert resposta.json()["scheduled_for"].startswith("2026-12-18T17:00:00")


def test_rf13_reagendar_sem_fuso_recusado(app: FastAPI) -> None:
    (publicacao_id,) = _semeia(app, [("tiktok", "agendado")])

    resposta = TestClient(app).post(
        f"/api/v1/publications/{publicacao_id}/reagendar",
        json={"scheduled_for": "2026-12-18T14:00:00"},
        headers=AUTH,
    )

    assert resposta.status_code == 422


def test_rf13_cancela_agendada_e_recusa_publicada(app: FastAPI) -> None:
    agendada, publicada = _semeia(app, [("youtube", "agendado"), ("youtube", "publicado")])
    cliente = TestClient(app)

    assert (
        cliente.post(f"/api/v1/publications/{agendada}/cancelar", headers=AUTH).json()["state"]
        == "cancelado"
    )
    recusada = cliente.post(f"/api/v1/publications/{publicada}/cancelar", headers=AUTH)
    assert recusada.status_code == 409


def test_rf13_reagendar_publicada_recusado_sem_mudar(app: FastAPI) -> None:
    (publicacao_id,) = _semeia(app, [("youtube", "publicado")])
    cliente = TestClient(app)

    resposta = cliente.post(
        f"/api/v1/publications/{publicacao_id}/reagendar",
        json={"scheduled_for": "2026-12-20T10:00:00Z"},
        headers=AUTH,
    )

    assert resposta.status_code == 409
    depois = cliente.get("/api/v1/publications?state=publicado", headers=AUTH).json()
    assert depois["items"][0]["scheduled_for"].startswith("2026-12-17T15:00:00")


def test_rf13_publicacao_inexistente_404(app: FastAPI) -> None:
    assert (
        TestClient(app).post("/api/v1/publications/999/cancelar", headers=AUTH).status_code == 404
    )


def test_rf14_historico_tentativas_na_api(app: FastAPI) -> None:
    """RF-14: o detalhe traz as tentativas em ordem e o job de envio da publicação."""
    (publicacao_id,) = _semeia(app, [("youtube", "falhou")])
    with Session(app.state.engine) as session:
        session.add_all(
            [
                PublicationAttempt(
                    publication_id=publicacao_id,
                    started_at=AMANHA,
                    finished_at=AMANHA,
                    result="aguardando_quota",
                    error_code="quota",
                    error_message="cota diária excedida",
                ),
                PublicationAttempt(
                    publication_id=publicacao_id,
                    started_at=AMANHA,
                    finished_at=None,
                    result="publicado",
                ),
                Job(
                    kind="publicar",
                    state="falhou",
                    payload={"publication_id": publicacao_id},
                    attempts=3,
                    error="rede recusou",
                    created_at=AMANHA,
                    updated_at=AMANHA,
                ),
                Job(
                    kind="publicar",
                    state="concluido",
                    payload={"publication_id": publicacao_id + 99},
                    attempts=1,
                    created_at=AMANHA,
                    updated_at=AMANHA,
                ),
            ]
        )
        session.commit()

    corpo = TestClient(app).get(f"/api/v1/publications/{publicacao_id}", headers=AUTH).json()

    assert corpo["account_name"] == "youtube"
    assert [t["result"] for t in corpo["attempts"]] == ["aguardando_quota", "publicado"]
    assert corpo["attempts"][0]["error_message"] == "cota diária excedida"
    assert corpo["jobs"] == [
        {"id": corpo["jobs"][0]["id"], "state": "falhou", "attempts": 3, "error": "rede recusou"}
    ]
    assert TestClient(app).get("/api/v1/publications/999", headers=AUTH).status_code == 404

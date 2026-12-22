"""Compromissos no motor: CRUD pela API e lembrete no horário (RF-30, F6-1-T03)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.main import create_app
from youchannel_engine.scheduler import lembretes

TOKEN = "token-de-teste-da-sessao"
BRASILIA = timezone(timedelta(hours=-3))


@pytest.fixture
def app(tmp_path: Path) -> Iterator[FastAPI]:
    migrate_database(tmp_path / "dados")
    aplicacao = create_app(Settings(port=8765, session_token=TOKEN, data_dir=tmp_path / "dados"))
    yield aplicacao
    aplicacao.state.engine.dispose()


def _corpo(**sobrescrita: object) -> dict[str, object]:
    base: dict[str, object] = {
        "kind": "gravacao",
        "title": "Gravação do episódio",
        "starts_at": "2026-12-17T14:00:00-03:00",
        "ends_at": "2026-12-17T16:00:00-03:00",
        "reminder_minutes": 30,
    }
    base.update(sobrescrita)
    return base


def test_rf30_crud_compromisso(app: FastAPI) -> None:
    cliente = TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"})

    criado = cliente.post("/api/v1/appointments", json=_corpo())
    assert criado.status_code == 201
    compromisso_id = criado.json()["id"]
    assert criado.json()["starts_at"].startswith("2026-12-17T17:00:00")  # gravado em UTC

    lista = cliente.get(
        "/api/v1/appointments",
        params={"inicio": "2026-12-17T00:00:00Z", "fim": "2026-12-18T00:00:00Z"},
    ).json()["items"]
    assert [item["id"] for item in lista] == [compromisso_id]

    assert cliente.get("/api/v1/appointments", params={"kind": "prazo"}).json()["items"] == []

    editado = cliente.put(
        f"/api/v1/appointments/{compromisso_id}", json=_corpo(title="Gravação revisada")
    )
    assert editado.status_code == 200
    assert editado.json()["title"] == "Gravação revisada"

    cancelado = cliente.post(f"/api/v1/appointments/{compromisso_id}/cancelar")
    assert cancelado.json()["state"] == "cancelado"
    assert cliente.get("/api/v1/appointments").json()["items"] == []
    assert cliente.put(f"/api/v1/appointments/{compromisso_id}", json=_corpo()).status_code == 409


def test_rf30_validacao_fim_depois_do_inicio(app: FastAPI) -> None:
    cliente = TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"})
    ruim = _corpo(starts_at="2026-12-17T16:00:00-03:00", ends_at="2026-12-17T14:00:00-03:00")
    assert cliente.post("/api/v1/appointments", json=ruim).status_code == 422
    sem_fuso = _corpo(starts_at="2026-12-17T14:00:00")
    assert cliente.post("/api/v1/appointments", json=sem_fuso).status_code == 422
    tipo_invalido = _corpo(kind="festa")
    assert cliente.post("/api/v1/appointments", json=tipo_invalido).status_code == 422


def test_rf30_lembrete_no_horario(app: FastAPI) -> None:
    cliente = TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"})
    cliente.post("/api/v1/appointments", json=_corpo())  # começa 17:00 UTC; lembrete 30 min antes
    engine = app.state.engine
    inicio = datetime(2026, 12, 17, 17, 0, tzinfo=UTC)

    assert lembretes.lembretes_vencidos(engine, inicio - timedelta(minutes=31)) == []

    disparados = lembretes.lembretes_vencidos(engine, inicio - timedelta(minutes=30))
    assert [d.title for d in disparados] == ["Gravação do episódio"]

    # Uma vez só: consultar de novo, ou reabrir o app, não repete o aviso.
    assert lembretes.lembretes_vencidos(engine, inicio) == []


def _criar_e_disparar(app: FastAPI) -> tuple[TestClient, int, datetime]:
    cliente = TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"})
    compromisso_id = cliente.post("/api/v1/appointments", json=_corpo()).json()["id"]
    inicio = datetime(2026, 12, 17, 17, 0, tzinfo=UTC)
    disparo = inicio - timedelta(minutes=30)
    assert [d.id for d in lembretes.lembretes_vencidos(app.state.engine, disparo)] == [
        compromisso_id
    ]
    return cliente, compromisso_id, disparo + timedelta(minutes=10)


@pytest.mark.parametrize(
    "mudanca",
    [
        {"title": "Gravação revisada"},
        {"notes": "levar o microfone"},
        {"location": "estúdio 2"},
        {"ends_at": "2026-12-17T17:00:00-03:00"},
        {"starts_at": "2026-12-17T17:00:00+00:00"},  # mesmo instante, outro fuso
    ],
    ids=["titulo", "notas", "local", "fim", "mesmo_instante"],
)
def test_r12_44_edicao_sem_mudar_horario_nao_repete_lembrete(
    app: FastAPI, mudanca: dict[str, object]
) -> None:
    cliente, compromisso_id, depois = _criar_e_disparar(app)

    editado = cliente.put(f"/api/v1/appointments/{compromisso_id}", json=_corpo(**mudanca))

    assert editado.status_code == 200
    assert lembretes.lembretes_vencidos(app.state.engine, depois) == []


def test_r12_44_notas_de_evento_passado_nao_disparam_lembrete(app: FastAPI) -> None:
    cliente, compromisso_id, _ = _criar_e_disparar(app)

    cliente.put(f"/api/v1/appointments/{compromisso_id}", json=_corpo(notes="ata"))

    dias_depois = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
    assert lembretes.lembretes_vencidos(app.state.engine, dias_depois) == []


@pytest.mark.parametrize(
    "mudanca",
    [
        {
            "starts_at": "2026-12-17T15:00:00-03:00",
            "ends_at": "2026-12-17T17:00:00-03:00",
        },
        {"reminder_minutes": 60},
    ],
    ids=["horario", "antecedencia"],
)
def test_r12_44_mudar_horario_ou_antecedencia_rearma_lembrete(
    app: FastAPI, mudanca: dict[str, object]
) -> None:
    cliente, compromisso_id, _ = _criar_e_disparar(app)

    cliente.put(f"/api/v1/appointments/{compromisso_id}", json=_corpo(**mudanca))

    novo_inicio = datetime(2026, 12, 17, 18, 0, tzinfo=UTC)
    disparados = lembretes.lembretes_vencidos(app.state.engine, novo_inicio)
    assert [d.id for d in disparados] == [compromisso_id]

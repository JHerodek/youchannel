"""R13-04: compromisso já encerrado não dispara lembrete, mesmo com o lembrete re-armado."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.main import create_app
from youchannel_engine.scheduler import lembretes

TOKEN = "token-de-teste-da-sessao"
INICIO = datetime(2026, 12, 17, 17, 0, tzinfo=UTC)
FIM = INICIO + timedelta(hours=2)


@pytest.fixture
def app(tmp_path: Path) -> Iterator[FastAPI]:
    migrate_database(tmp_path / "dados")
    aplicacao = create_app(Settings(port=8765, session_token=TOKEN, data_dir=tmp_path / "dados"))
    yield aplicacao
    aplicacao.state.engine.dispose()


def _corpo(reminder_minutes: int) -> dict[str, object]:
    return {
        "kind": "gravacao",
        "title": "Gravação do episódio",
        "starts_at": INICIO.isoformat(),
        "ends_at": FIM.isoformat(),
        "reminder_minutes": reminder_minutes,
    }


def _criar_disparar_e_mudar_antecedencia(app: FastAPI) -> int:
    cliente = TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"})
    compromisso_id: int = cliente.post("/api/v1/appointments", json=_corpo(30)).json()["id"]
    disparo = INICIO - timedelta(minutes=30)
    assert [d.id for d in lembretes.lembretes_vencidos(app.state.engine, disparo)] == [
        compromisso_id
    ]
    editado = cliente.put(f"/api/v1/appointments/{compromisso_id}", json=_corpo(15))
    assert editado.status_code == 200
    return compromisso_id


@pytest.mark.parametrize(
    "agora", [FIM, FIM + timedelta(days=3)], ids=["no_instante_do_fim", "tres_dias_depois"]
)
def test_r13_04_compromisso_encerrado_nao_dispara_ao_mudar_antecedencia(
    app: FastAPI, agora: datetime
) -> None:
    _criar_disparar_e_mudar_antecedencia(app)

    assert lembretes.lembretes_vencidos(app.state.engine, agora) == []


@pytest.mark.parametrize(
    "agora",
    [INICIO - timedelta(minutes=15), FIM - timedelta(minutes=1)],
    ids=["antes_do_inicio", "em_andamento"],
)
def test_r13_04_compromisso_nao_encerrado_continua_disparando(
    app: FastAPI, agora: datetime
) -> None:
    compromisso_id = _criar_disparar_e_mudar_antecedencia(app)

    disparados = lembretes.lembretes_vencidos(app.state.engine, agora)

    assert [d.id for d in disparados] == [compromisso_id]

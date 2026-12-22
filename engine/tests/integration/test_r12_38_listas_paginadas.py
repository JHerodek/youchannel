"""R12-38: as rotas de listagem entregam os registros além dos 200 primeiros, por páginas.

Contrato de que o app depende para mostrar os mais novos na Fila e na Revisão (RF-02, RF-05,
RNF-02).
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import Item, Job
from youchannel_engine.main import create_app

TOKEN = "token-de-teste-da-sessao"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
T0 = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)
TOTAL = 501


@pytest.fixture
def app(tmp_path: Path) -> Iterator[FastAPI]:
    migrate_database(tmp_path / "dados")
    settings = Settings(port=8765, session_token=TOKEN, data_dir=tmp_path / "dados")
    aplicacao = create_app(settings)
    yield aplicacao
    aplicacao.state.engine.dispose()


def _semear(app: FastAPI) -> None:
    with Session(app.state.engine) as session:
        for numero in range(TOTAL):
            session.add(
                Item(
                    source_path=f"/videos/{numero}.mp4",
                    file_hash=f"hash-{numero}",
                    duration_ms=60_000,
                    width=1920,
                    height=1080,
                    state="em_revisao",
                    created_at=T0,
                )
            )
            session.add(Job(kind="transcrever", state="concluido", created_at=T0, updated_at=T0))
        session.commit()


@pytest.mark.parametrize("rota", ["/api/v1/jobs", "/api/v1/videos"])
def test_r12_38_paginas_cobrem_ate_o_registro_mais_novo(app: FastAPI, rota: str) -> None:
    _semear(app)
    # Sem `with`: o lifespan não sobe workers, então nada muda a fila durante o teste.
    client = TestClient(app)

    vistos: list[int] = []
    total = TOTAL
    while len(vistos) < total:
        corpo = client.get(f"{rota}?limit=200&offset={len(vistos)}", headers=AUTH).json()
        assert corpo["items"]
        total = corpo["total"]
        vistos += [linha["id"] for linha in corpo["items"]]

    assert total == TOTAL
    assert vistos == list(range(1, TOTAL + 1))

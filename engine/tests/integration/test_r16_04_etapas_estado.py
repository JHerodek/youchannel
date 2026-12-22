"""R16-04: trocar etapas não vale em item concluído ou descartado (RF-21, RN-05)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import Item, Job, Transcript
from youchannel_engine.main import create_app

TOKEN = "token-de-teste-da-sessao"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


@pytest.fixture
def app(tmp_path: Path) -> Iterator[FastAPI]:
    migrate_database(tmp_path / "dados")
    aplicacao = create_app(Settings(port=8765, session_token=TOKEN, data_dir=tmp_path / "dados"))
    yield aplicacao
    aplicacao.state.engine.dispose()


def _item(app: FastAPI, estado: str) -> int:
    with Session(app.state.engine) as session:
        item = Item(
            source_path="bruto.mp4",
            file_hash="h",
            state=estado,
            created_at=datetime(2026, 12, 16, 12, 0, tzinfo=UTC),
        )
        session.add(item)
        session.flush()
        session.add(Transcript(item_id=item.id, language="pt", text="olá", segments=[]))
        session.commit()
        return item.id


@pytest.mark.parametrize("estado", ["concluido", "descartado"])
def test_rf21_etapas_em_item_encerrado_responde_409(app: FastAPI, estado: str) -> None:
    item_id = _item(app, estado)
    client = TestClient(app)
    caminho = f"/api/v1/videos/{item_id}/etapas"

    resposta = client.put(caminho, json={"etapas": {"legendas": True}}, headers=AUTH)

    assert resposta.status_code == 409
    assert resposta.headers["content-type"].startswith("application/problem+json")
    assert estado in resposta.json()["detail"]
    with Session(app.state.engine) as session:
        assert session.scalars(select(Job).where(Job.item_id == item_id)).all() == []
        item = session.get(Item, item_id)
        assert item is not None
        assert not item.etapas

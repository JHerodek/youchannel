"""Escolha de quadro ou capa na tela Revisão (RF-20, F4-T04b).

Usa o handler real de `gerar_thumbnails` sobre um vídeo sintético preto; sem rede e sem LLM.
"""

from __future__ import annotations

import subprocess
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import Derivative, Item, ItemMetadata, Setting
from youchannel_engine.jobs.queue import JobQueue
from youchannel_engine.jobs.worker import Worker
from youchannel_engine.main import create_app
from youchannel_engine.pipeline.thumbnails.handler import criar_handler_thumbnails

TOKEN = "token-de-teste-da-sessao"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
T0 = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)


@pytest.fixture
def app(tmp_path: Path) -> Iterator[FastAPI]:
    migrate_database(tmp_path / "dados")
    aplicacao = create_app(Settings(port=8765, session_token=TOKEN, data_dir=tmp_path / "dados"))
    yield aplicacao
    aplicacao.state.engine.dispose()


def _video_preto(caminho: Path) -> Path:
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-i", "color=c=black:s=320x180:d=6:r=10",
            "-c:v", "mpeg4", "-pix_fmt", "yuv420p", str(caminho),
        ],
        check=True, timeout=120, capture_output=True,
    )  # fmt: skip
    return caminho


def _item_com_miniaturas(app: FastAPI, tmp_path: Path) -> int:
    """Gera quadros e capa de verdade com o handler, num item com título do YouTube."""
    engine = app.state.engine
    video = _video_preto(tmp_path / "bruto.mp4")
    with Session(engine) as session:
        session.add(Setting(key="thumbnails_enabled", value="true"))
        item = Item(source_path=str(video), file_hash="h", state="transcrito", created_at=T0)
        session.add(item)
        session.flush()
        session.add(
            ItemMetadata(
                item_id=item.id, network="youtube", title="Título da capa",
                description="", hashtags=[], tags=[], adjusted=False, created_at=T0,
            )
        )  # fmt: skip
        session.commit()
        item_id = item.id
    fila = JobQueue(engine)
    fila.enqueue(item_id, "gerar_thumbnails")
    handler = criar_handler_thumbnails(engine, tmp_path / "dados" / "derivados")
    Worker(fila, {"gerar_thumbnails": handler}).process_next()
    return item_id


def test_rf20_escolhe_quadro(app: FastAPI, tmp_path: Path) -> None:
    item_id = _item_com_miniaturas(app, tmp_path)
    client = TestClient(app)

    lista = client.get(f"/api/v1/videos/{item_id}/miniaturas", headers=AUTH).json()["items"]
    assert len(lista) == 4
    assert all(m["data_url"].startswith("data:image/jpeg;base64,") for m in lista)
    assert not any(m["escolhida"] for m in lista)

    quadro = next(m for m in lista if m["kind"] == "quadro")
    resposta = client.put(
        f"/api/v1/videos/{item_id}/miniaturas/{quadro['id']}/escolha", headers=AUTH
    )
    assert resposta.status_code == 200
    escolhidas = [m["id"] for m in resposta.json()["items"] if m["escolhida"]]
    assert escolhidas == [quadro["id"]]

    capa = next(m for m in lista if m["kind"] == "capa")
    resposta = client.put(f"/api/v1/videos/{item_id}/miniaturas/{capa['id']}/escolha", headers=AUTH)
    escolhidas = [m["id"] for m in resposta.json()["items"] if m["escolhida"]]
    assert escolhidas == [capa["id"]]  # escolher outra limpa a anterior: só uma marcada

    with Session(app.state.engine) as session:
        marcados = [
            d.id for d in session.query(Derivative).all() if (d.params or {}).get("escolhida")
        ]
    assert marcados == [capa["id"]]


def test_rf20_escolha_de_outro_item_ou_inexistente_da_404(app: FastAPI, tmp_path: Path) -> None:
    item_id = _item_com_miniaturas(app, tmp_path)
    client = TestClient(app)
    assert (
        client.put(f"/api/v1/videos/{item_id}/miniaturas/9999/escolha", headers=AUTH).status_code
        == 404
    )
    assert client.get("/api/v1/videos/9999/miniaturas", headers=AUTH).status_code == 404

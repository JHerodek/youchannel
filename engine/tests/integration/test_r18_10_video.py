"""R18-10 (EF seção 12): o player da Revisão recebe o mesmo arquivo que seria publicado."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import Derivative, Item
from youchannel_engine.main import create_app
from youchannel_engine.pipeline.edit.etapas import DERIVADO_DA_ETAPA, ETAPA_CORTE

TOKEN = "token-de-teste-da-sessao"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
BRUTO = b"conteudo-do-video-bruto"
DERIVADO = b"0123456789-conteudo-do-derivado"


@pytest.fixture
def app(tmp_path: Path) -> Iterator[FastAPI]:
    migrate_database(tmp_path / "dados")
    settings = Settings(port=8765, session_token=TOKEN, data_dir=tmp_path / "dados")
    aplicacao = create_app(settings)
    yield aplicacao
    aplicacao.state.engine.dispose()


@pytest.fixture
def client(app: FastAPI) -> TestClient:
    return TestClient(app)


def _item(app: FastAPI, pasta: Path, derivado: bool) -> int:
    bruto = pasta / "aula.mp4"
    bruto.write_bytes(BRUTO)
    with Session(app.state.engine) as session:
        item = Item(
            source_path=str(bruto),
            file_hash="abc",
            state="transcrito",
            etapas={ETAPA_CORTE: True},
        )
        session.add(item)
        session.flush()
        if derivado:
            corte = pasta / "aula-corte.mp4"
            corte.write_bytes(DERIVADO)
            session.add(
                Derivative(item_id=item.id, kind=DERIVADO_DA_ETAPA[ETAPA_CORTE], path=str(corte))
            )
        session.commit()
        return item.id


def test_r18_10_serve_o_derivado_final(client: TestClient, app: FastAPI, tmp_path: Path) -> None:
    video_id = _item(app, tmp_path, derivado=True)

    resposta = client.get(f"/api/v1/videos/{video_id}/video", headers=AUTH)

    assert resposta.status_code == 200
    assert resposta.content == DERIVADO
    assert resposta.headers["content-type"] == "video/mp4"
    assert resposta.headers["accept-ranges"] == "bytes"
    assert resposta.headers["cache-control"] == "no-store"


def test_r18_10_atende_range(client: TestClient, app: FastAPI, tmp_path: Path) -> None:
    video_id = _item(app, tmp_path, derivado=True)

    resposta = client.get(
        f"/api/v1/videos/{video_id}/video", headers={**AUTH, "Range": "bytes=2-5"}
    )

    assert resposta.status_code == 206
    assert resposta.content == DERIVADO[2:6]
    assert resposta.headers["content-range"] == f"bytes 2-5/{len(DERIVADO)}"


def test_r18_10_sem_derivado_serve_o_bruto(
    client: TestClient, app: FastAPI, tmp_path: Path
) -> None:
    video_id = _item(app, tmp_path, derivado=False)

    resposta = client.get(f"/api/v1/videos/{video_id}/video", headers=AUTH)

    assert resposta.content == BRUTO


def test_r18_10_item_ou_arquivo_ausente_e_404(
    client: TestClient, app: FastAPI, tmp_path: Path
) -> None:
    video_id = _item(app, tmp_path, derivado=False)
    (tmp_path / "aula.mp4").unlink()

    assert client.get(f"/api/v1/videos/{video_id}/video", headers=AUTH).status_code == 404
    assert client.get("/api/v1/videos/999/video", headers=AUTH).status_code == 404


def test_r18_10_exige_o_token(client: TestClient, app: FastAPI, tmp_path: Path) -> None:
    video_id = _item(app, tmp_path, derivado=False)

    assert client.get(f"/api/v1/videos/{video_id}/video").status_code == 401

"""Rotas `/api/v1/videos` e `/api/v1/jobs` (F2-1-T03, RF-01, RF-02, RN-09)."""

from __future__ import annotations

import json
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
from youchannel_engine.db.models import Item, Job
from youchannel_engine.jobs.queue import JobQueue, JobState
from youchannel_engine.main import create_app
from youchannel_engine.openapi_export import exporta

TOKEN = "token-de-teste-da-sessao"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
T0 = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)
CAMINHO = "/videos/brutos/aula.mp4"


@pytest.fixture
def app(tmp_path: Path) -> Iterator[FastAPI]:
    migrate_database(tmp_path / "dados")
    settings = Settings(port=8765, session_token=TOKEN, data_dir=tmp_path / "dados")
    aplicacao = create_app(settings)
    yield aplicacao
    aplicacao.state.engine.dispose()


@pytest.fixture
def client(app: FastAPI) -> TestClient:
    # Sem `with`: o lifespan não sobe workers, então nada muda a fila durante o teste.
    return TestClient(app)


def _seed_item(app: FastAPI, caminho: str = CAMINHO) -> int:
    with Session(app.state.engine) as session:
        item = Item(
            source_path=caminho,
            file_hash="abc123",
            duration_ms=60_000,
            width=1920,
            height=1080,
            state="importado",
            created_at=T0,
        )
        session.add(item)
        session.commit()
        return item.id


def test_rf01_importar_responde_202_com_job(client: TestClient, app: FastAPI) -> None:
    resposta = client.post("/api/v1/videos", json={"paths": [CAMINHO]}, headers=AUTH)

    assert resposta.status_code == 202
    job_id = resposta.json()["job_id"]
    with Session(app.state.engine) as session:
        job = session.get(Job, job_id)
        assert job is not None
        assert job.kind == "importar"
        assert job.state == JobState.NA_FILA
        assert job.item_id is None
        assert job.payload == {"paths": [CAMINHO]}


def test_rf01_importar_aceita_caminho_windows(client: TestClient) -> None:
    caminho = "C:\\Videos\\Brutos\\aula.mp4"

    resposta = client.post("/api/v1/videos", json={"paths": [caminho]}, headers=AUTH)

    assert resposta.status_code == 202


@pytest.mark.parametrize(
    "corpo",
    [
        {"paths": ["relativo/aula.mp4"]},
        {"paths": [""]},
        {"paths": []},
        {"paths": "/videos/aula.mp4"},
        {},
    ],
)
def test_rf01_importar_rejeita_entrada_invalida(
    client: TestClient, corpo: dict[str, object]
) -> None:
    resposta = client.post("/api/v1/videos", json=corpo, headers=AUTH)

    assert resposta.status_code == 422
    assert resposta.headers["content-type"].startswith("application/problem+json")
    assert resposta.json()["status"] == 422


def test_rf01_importar_sem_token_401(client: TestClient) -> None:
    resposta = client.post("/api/v1/videos", json={"paths": [CAMINHO]})

    assert resposta.status_code == 401


def test_rf01_listar_videos_com_paginacao(client: TestClient, app: FastAPI) -> None:
    ids = [_seed_item(app, f"/videos/{n}.mp4") for n in range(3)]

    resposta = client.get("/api/v1/videos?limit=2&offset=1", headers=AUTH)

    assert resposta.status_code == 200
    corpo = resposta.json()
    assert corpo["total"] == 3
    assert corpo["limit"] == 2
    assert corpo["offset"] == 1
    assert [item["id"] for item in corpo["items"]] == ids[1:]


def test_rf01_listar_videos_limite_maximo(client: TestClient) -> None:
    assert client.get("/api/v1/videos?limit=500", headers=AUTH).status_code == 422


def test_rf01_detalhar_video(client: TestClient, app: FastAPI) -> None:
    video_id = _seed_item(app)

    resposta = client.get(f"/api/v1/videos/{video_id}", headers=AUTH)

    assert resposta.status_code == 200
    corpo = resposta.json()
    assert corpo["id"] == video_id
    assert corpo["source_path"] == CAMINHO
    assert corpo["duration_ms"] == 60_000
    assert corpo["width"] == 1920
    assert corpo["height"] == 1080
    assert corpo["state"] == "importado"
    assert corpo["warnings"] == []


def test_rn09_datas_da_api_saem_em_utc(client: TestClient, app: FastAPI) -> None:
    video_id = _seed_item(app)

    corpo = client.get(f"/api/v1/videos/{video_id}", headers=AUTH).json()

    assert corpo["created_at"] == "2026-12-15T12:00:00Z"


def test_rf01_detalhar_video_inexistente_404(client: TestClient) -> None:
    resposta = client.get("/api/v1/videos/999", headers=AUTH)

    assert resposta.status_code == 404
    assert resposta.headers["content-type"].startswith("application/problem+json")
    assert resposta.json()["title"] == "Not Found"


def test_rf02_consultar_job_mostra_estado_e_progresso(client: TestClient, app: FastAPI) -> None:
    job_id = client.post("/api/v1/videos", json={"paths": [CAMINHO]}, headers=AUTH).json()["job_id"]
    with Session(app.state.engine) as session:
        job = session.get(Job, job_id)
        assert job is not None
        job.state = JobState.EM_EXECUCAO
        job.progress = 40
        session.commit()

    corpo = client.get(f"/api/v1/jobs/{job_id}", headers=AUTH).json()

    assert corpo["id"] == job_id
    assert corpo["state"] == "em_execucao"
    assert corpo["progress"] == 40
    assert corpo["attempts"] == 0
    assert corpo["item_id"] is None


def test_rf02_job_inexistente_404(client: TestClient) -> None:
    resposta = client.get("/api/v1/jobs/999", headers=AUTH)

    assert resposta.status_code == 404
    assert resposta.headers["content-type"].startswith("application/problem+json")


def test_rf02_listar_jobs_filtra_por_item(client: TestClient, app: FastAPI) -> None:
    video_id = _seed_item(app)
    with Session(app.state.engine) as session:
        session.add_all(
            [
                Job(item_id=video_id, kind="transcrever", state="na_fila", progress=0),
                Job(item_id=video_id, kind="metadados", state="na_fila", progress=0),
                Job(item_id=None, kind="importar", state="na_fila", progress=0),
            ]
        )
        session.commit()

    todos = client.get("/api/v1/jobs", headers=AUTH).json()
    do_video = client.get(f"/api/v1/jobs?item_id={video_id}", headers=AUTH).json()

    assert todos["total"] == 3
    assert do_video["total"] == 2
    assert {job["kind"] for job in do_video["items"]} == {"transcrever", "metadados"}


def test_rf02_jobs_do_banco_estao_disponiveis_pela_api(client: TestClient, app: FastAPI) -> None:
    with Session(app.state.engine) as session:
        session.add(Job(item_id=None, kind="importar", state="na_fila", progress=0))
        session.commit()
        job_id = session.scalars(select(Job.id)).one()

    assert client.get(f"/api/v1/jobs/{job_id}", headers=AUTH).status_code == 200


def test_rnf06_openapi_exporta_as_rotas_sem_segredo(tmp_path: Path) -> None:
    destino = tmp_path / "saida" / "openapi.json"

    exporta(destino)

    schema = json.loads(destino.read_text(encoding="utf-8"))
    assert {"/api/v1/videos", "/api/v1/videos/{video_id}", "/api/v1/jobs/{job_id}"} <= set(
        schema["paths"]
    )
    assert TOKEN not in destino.read_text(encoding="utf-8")
    assert "exportacao" not in destino.read_text(encoding="utf-8")


def _job_na_fila(app: FastAPI) -> int:
    return JobQueue(app.state.engine).enqueue(None, "transcrever", now=T0)


def test_rf02_api_pausa_retoma_e_cancela(client: TestClient, app: FastAPI) -> None:
    job_id = _job_na_fila(app)
    pausado = client.post(f"/api/v1/jobs/{job_id}/pausar", headers=AUTH)
    assert pausado.status_code == 200
    assert pausado.json()["state"] == "pausado"
    retomado = client.post(f"/api/v1/jobs/{job_id}/retomar", headers=AUTH)
    assert retomado.json()["state"] == "na_fila"
    cancelado = client.post(f"/api/v1/jobs/{job_id}/cancelar", headers=AUTH)
    assert cancelado.json()["state"] == "cancelado"


def test_rf02_api_repetir_job_cancelado(client: TestClient, app: FastAPI) -> None:
    job_id = _job_na_fila(app)
    client.post(f"/api/v1/jobs/{job_id}/cancelar", headers=AUTH)
    repetido = client.post(f"/api/v1/jobs/{job_id}/repetir", headers=AUTH)
    assert repetido.status_code == 200
    assert repetido.json()["state"] == "na_fila"
    assert repetido.json()["attempts"] == 0


def test_rf02_api_acao_invalida_responde_409(client: TestClient, app: FastAPI) -> None:
    job_id = _job_na_fila(app)
    resposta = client.post(f"/api/v1/jobs/{job_id}/repetir", headers=AUTH)
    assert resposta.status_code == 409


def test_rf02_api_acao_em_job_inexistente_responde_404(client: TestClient) -> None:
    resposta = client.post("/api/v1/jobs/999/cancelar", headers=AUTH)
    assert resposta.status_code == 404

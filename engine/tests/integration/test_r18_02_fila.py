"""R18-02: "Repetir" e a troca de etapas respeitam edição pendente e publicação cancelada."""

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
from youchannel_engine.db.models import Account, Derivative, Item, Job, Publication, Transcript
from youchannel_engine.jobs.queue import JobState
from youchannel_engine.jobs.worker import Worker
from youchannel_engine.main import create_app, handlers_do_pipeline
from youchannel_engine.pipeline.edit.etapas import salva_etapas_do_item

TOKEN = "token-de-teste-da-sessao"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


@pytest.fixture
def app(tmp_path: Path) -> Iterator[FastAPI]:
    migrate_database(tmp_path / "dados")
    aplicacao = create_app(Settings(port=8765, session_token=TOKEN, data_dir=tmp_path / "dados"))
    yield aplicacao
    aplicacao.state.engine.dispose()


def _item(app: FastAPI) -> int:
    with Session(app.state.engine) as session:
        item = Item(
            source_path="bruto.mp4",
            file_hash="h",
            state="transcrito",
            created_at=datetime(2026, 12, 16, 12, 0, tzinfo=UTC),
        )
        session.add(item)
        session.flush()
        session.add(Transcript(item_id=item.id, language="pt", text="olá", segments=[]))
        session.commit()
        return item.id


def _job(app: FastAPI, job_id: int) -> Job:
    with Session(app.state.engine) as session:
        return session.get_one(Job, job_id)


def _jobs(app: FastAPI, kind: str) -> list[Job]:
    with Session(app.state.engine) as session:
        return list(session.scalars(select(Job).where(Job.kind == kind)))


def _cancelado(app: FastAPI, item_id: int, kind: str) -> int:
    job_id: int = app.state.queue.enqueue(item_id, kind)
    app.state.queue.cancel(job_id)
    return job_id


@pytest.mark.parametrize(
    "kind_cancelado", ["cortar_silencios", "reenquadrar", "legendar", "gerar_thumbnails"]
)
def test_r18_02_repetir_edicao_com_outra_edicao_ativa_da_409(
    app: FastAPI, kind_cancelado: str
) -> None:
    item_id = _item(app)
    antigo = _cancelado(app, item_id, kind_cancelado)
    client = TestClient(app)
    troca = client.put(
        f"/api/v1/videos/{item_id}/etapas", json={"etapas": {"legendas": False}}, headers=AUTH
    )
    assert troca.status_code == 200

    resposta = client.post(f"/api/v1/jobs/{antigo}/repetir", headers=AUTH)

    assert resposta.status_code == 409
    assert resposta.headers["content-type"].startswith("application/problem+json")
    assert "edição" in resposta.json()["detail"]
    assert _job(app, antigo).state == JobState.CANCELADO


def test_r18_02_repetir_edicao_sem_outra_ativa_continua_valendo(app: FastAPI) -> None:
    antigo = _cancelado(app, _item(app), "legendar")

    resposta = TestClient(app).post(f"/api/v1/jobs/{antigo}/repetir", headers=AUTH)

    assert resposta.status_code == 200
    assert resposta.json()["state"] == JobState.NA_FILA
    assert _job(app, antigo).state == JobState.NA_FILA


def test_r18_02_etapas_com_metadados_na_fila_da_409(app: FastAPI) -> None:
    item_id = _item(app)
    app.state.queue.enqueue(item_id, "metadados")

    resposta = TestClient(app).put(
        f"/api/v1/videos/{item_id}/etapas", json={"etapas": {"legendas": False}}, headers=AUTH
    )

    assert resposta.status_code == 409
    assert _jobs(app, "cortar_silencios") == []


@pytest.mark.parametrize(
    ("kind", "etapa", "derivado"),
    [("legendar", "legendas", "legendado"), ("reenquadrar", "reenquadramento", "reenquadrado")],
)
def test_r18_02_arquivo_em_uso_e_erro_temporario(
    app: FastAPI,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    kind: str,
    etapa: str,
    derivado: str,
) -> None:
    item_id = _item(app)
    salva_etapas_do_item(app.state.engine, item_id, {etapa: False})
    pasta = tmp_path / "dados" / "derivados"
    pasta.mkdir(parents=True, exist_ok=True)
    arquivo = pasta / f"item-{item_id}-{derivado}.mp4"
    arquivo.write_bytes(b"x")
    with Session(app.state.engine) as session:
        session.add(Derivative(item_id=item_id, kind=derivado, path=str(arquivo)))
        session.commit()

    def em_uso(self: Path, missing_ok: bool = False) -> None:
        raise PermissionError(32, "file in use", str(self))

    monkeypatch.setattr(Path, "unlink", em_uso)
    fila = app.state.queue
    job_id = fila.enqueue(item_id, kind)
    settings = Settings(port=8765, session_token=TOKEN, data_dir=tmp_path / "dados")
    Worker(fila, handlers_do_pipeline(settings, app.state.engine, fila)).process_next()

    job = _job(app, job_id)
    assert job.state == JobState.NA_FILA
    assert job.attempts == 1


def _publicacao_com_job(app: FastAPI, item_id: int) -> tuple[int, int]:
    with Session(app.state.engine) as session:
        conta = Account(network="youtube", external_id="canal", display_name="c", state="conectada")
        session.add(conta)
        session.flush()
        publicacao = Publication(
            item_id=item_id, account_id=conta.id, network="youtube", state="enfileirada"
        )
        session.add(publicacao)
        session.commit()
        publicacao_id = publicacao.id
    job_id = app.state.queue.enqueue(item_id, "publicar", {"publication_id": publicacao_id})
    return publicacao_id, job_id


def test_r18_02_repetir_publicar_de_publicacao_cancelada_da_409(app: FastAPI) -> None:
    publicacao_id, job_id = _publicacao_com_job(app, _item(app))
    client = TestClient(app)
    cancelado = client.post(f"/api/v1/jobs/{job_id}/cancelar", headers=AUTH)
    assert cancelado.json()["publicacao_cancelada"] is True

    resposta = client.post(f"/api/v1/jobs/{job_id}/repetir", headers=AUTH)

    assert resposta.status_code == 409
    assert resposta.headers["content-type"].startswith("application/problem+json")
    assert "publicação cancelada: crie outro agendamento" in resposta.json()["detail"]
    assert _job(app, job_id).state == JobState.CANCELADO
    with Session(app.state.engine) as session:
        assert session.get_one(Publication, publicacao_id).state == "cancelado"
    lista = client.get("/api/v1/jobs", headers=AUTH).json()["items"]
    assert lista[0]["publicacao_cancelada"] is True
    assert client.get(f"/api/v1/jobs/{job_id}", headers=AUTH).json()["publicacao_cancelada"] is True


def test_r18_02_repetir_publicar_falho_continua_valendo(app: FastAPI) -> None:
    _, job_id = _publicacao_com_job(app, _item(app))
    app.state.queue.fail_definitive(job_id, "erro")

    resposta = TestClient(app).post(f"/api/v1/jobs/{job_id}/repetir", headers=AUTH)

    assert resposta.status_code == 200
    assert resposta.json()["publicacao_cancelada"] is False
    assert _job(app, job_id).state == JobState.NA_FILA

"""Etapas de edição ligadas por padrão e por vídeo (RF-22, F4-T06).

Vídeo sintético gerado pelo FFmpeg; sem rede e sem LLM. O aceite é `test_rf22_etapas_configuraveis`.
"""

from __future__ import annotations

import subprocess
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from youchannel_engine import settings_store
from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import Account, Derivative, Item, Job, Publication, Transcript
from youchannel_engine.jobs.chain import KIND_LEGENDAR, depois_da_legendagem
from youchannel_engine.jobs.queue import JobQueue
from youchannel_engine.jobs.worker import JobContext, Worker
from youchannel_engine.main import create_app
from youchannel_engine.pipeline.edit.etapas import (
    ETAPA_LEGENDAS,
    ETAPA_REENQUADRAMENTO,
    derivado_final,
    etapas_do_item,
    salva_etapas_do_item,
)
from youchannel_engine.pipeline.edit.handler_legendas import criar_handler_legendar

TOKEN = "token-de-teste-da-sessao"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
T0 = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)


@pytest.fixture
def app(tmp_path: Path) -> Iterator[FastAPI]:
    migrate_database(tmp_path / "dados")
    aplicacao = create_app(Settings(port=8765, session_token=TOKEN, data_dir=tmp_path / "dados"))
    yield aplicacao
    aplicacao.state.engine.dispose()


def _video(caminho: Path) -> Path:
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-i", "color=c=black:s=320x180:d=4:r=10",
            "-c:v", "mpeg4", "-pix_fmt", "yuv420p", str(caminho),
        ],
        check=True, timeout=120, capture_output=True,
    )  # fmt: skip
    return caminho


def _item_transcrito(app: FastAPI, tmp_path: Path) -> int:
    video = _video(tmp_path / "bruto.mp4")
    segmentos = [{"start": 0.5, "end": 1.5, "text": "olá mundo", "words": [
        {"text": "olá", "start": 0.5, "end": 0.9},
        {"text": "mundo", "start": 1.0, "end": 1.5},
    ]}]  # fmt: skip
    with Session(app.state.engine) as session:
        item = Item(source_path=str(video), file_hash="h", state="transcrito", created_at=T0)
        session.add(item)
        session.flush()
        session.add(
            Transcript(item_id=item.id, language="pt", text="olá mundo", segments=segmentos)
        )
        session.commit()
        return item.id


def _rodar(app: FastAPI, kind: str, handler, item_id: int, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    fila = JobQueue(app.state.engine)
    fila.enqueue(item_id, kind)
    Worker(fila, {kind: handler}).process_next()


def _concluir_jobs(app: FastAPI) -> None:
    fila = JobQueue(app.state.engine)
    while (job := fila.claim_next()) is not None:
        fila.complete(job.id)


def test_fc1_t18_uma_cadeia_de_edicao_por_item(app: FastAPI, tmp_path: Path) -> None:
    item_id = _item_transcrito(app, tmp_path)
    client = TestClient(app)
    caminho = f"/api/v1/videos/{item_id}/etapas"
    assert client.put(caminho, json={"etapas": {"legendas": True}}, headers=AUTH).status_code == 200

    # Já há job de edição pendente: 409, sem gravar a escolha nem enfileirar outro job.
    resposta = client.put(caminho, json={"etapas": {"legendas": False}}, headers=AUTH)
    assert resposta.status_code == 409
    assert client.get(caminho, headers=AUTH).json()["etapas"]["legendas"]["ativa"] is True
    with Session(app.state.engine) as session:
        assert len(session.scalars(select(Job).where(Job.item_id == item_id)).all()) == 1

    # Terminada a cadeia, a próxima troca é aceita.
    _concluir_jobs(app)
    assert (
        client.put(caminho, json={"etapas": {"legendas": False}}, headers=AUTH).status_code == 200
    )


@pytest.mark.parametrize("estado", ["enfileirada", "publicando"])
def test_fc2_t06_etapas_com_publicacao_ativa_responde_409(
    app: FastAPI, tmp_path: Path, estado: str
) -> None:
    item_id = _item_transcrito(app, tmp_path)
    with Session(app.state.engine) as session:
        conta = Account(network="youtube", display_name="c", external_id="ext", state="conectada")
        session.add(conta)
        session.flush()
        session.add(
            Publication(
                item_id=item_id, account_id=conta.id, network="youtube", state=estado,
                scheduled_for=T0,
            )
        )  # fmt: skip
        session.commit()
    client = TestClient(app)
    caminho = f"/api/v1/videos/{item_id}/etapas"

    resposta = client.put(caminho, json={"etapas": {"legendas": True}}, headers=AUTH)

    assert resposta.status_code == 409
    assert client.get(caminho, headers=AUTH).json()["etapas"]["legendas"]["personalizada"] is False
    with Session(app.state.engine) as session:
        assert session.scalars(select(Job).where(Job.item_id == item_id)).all() == []


def test_r5_a5_troca_de_etapas_apaga_upload_url_das_nao_enviadas(
    app: FastAPI, tmp_path: Path
) -> None:
    item_id = _item_transcrito(app, tmp_path)
    with Session(app.state.engine) as session:
        conta = Account(network="youtube", display_name="c", external_id="ext", state="conectada")
        session.add(conta)
        session.flush()
        sem_envio = Publication(
            item_id=item_id, account_id=conta.id, network="youtube", state="falhou",
            scheduled_for=T0, upload_url="https://upload.example/sessao-antiga",
        )  # fmt: skip
        com_envio = Publication(
            item_id=item_id, account_id=conta.id, network="youtube", state="falhou",
            scheduled_for=T0, upload_url="https://upload.example/outra", external_id="yt-1",
        )  # fmt: skip
        session.add_all([sem_envio, com_envio])
        session.commit()
        sem_id, com_id = sem_envio.id, com_envio.id
    client = TestClient(app)

    resposta = client.put(
        f"/api/v1/videos/{item_id}/etapas", json={"etapas": {"legendas": True}}, headers=AUTH
    )

    assert resposta.status_code == 200
    with Session(app.state.engine) as session:
        assert session.get(Publication, sem_id).upload_url is None  # type: ignore[union-attr]
        mantida = session.get(Publication, com_id)
        assert mantida is not None and mantida.external_id == "yt-1"
        assert mantida.upload_url == "https://upload.example/outra"


def test_rf22_etapas_configuraveis(app: FastAPI, tmp_path: Path) -> None:
    item_id = _item_transcrito(app, tmp_path)
    engine = app.state.engine
    client = TestClient(app)
    caminho = f"/api/v1/videos/{item_id}/etapas"

    # Padrão das Configurações: tudo desligado.
    padrao = client.get(caminho, headers=AUTH).json()["etapas"]
    assert all(e["ativa"] is False and e["personalizada"] is False for e in padrao.values())

    # O padrão muda para o vídeo que não tem escolha própria.
    settings_store.gravar(engine, {"reframe_enabled": "true"})
    assert client.get(caminho, headers=AUTH).json()["etapas"]["reenquadramento"]["ativa"] is True

    # Escolha deste vídeo vence o padrão, nos dois sentidos.
    resposta = client.put(
        caminho, json={"etapas": {"reenquadramento": False, "legendas": True}}, headers=AUTH
    )
    assert resposta.status_code == 200
    etapas = resposta.json()["etapas"]
    assert etapas["reenquadramento"] == {"ativa": False, "personalizada": True}
    assert etapas["legendas"] == {"ativa": True, "personalizada": True}

    # A cadeia anterior termina antes da próxima troca (FC1-T18: uma cadeia por vez).
    _concluir_jobs(app)

    # `null` devolve a etapa ao padrão.
    etapas = client.put(caminho, json={"etapas": {"reenquadramento": None}}, headers=AUTH).json()[
        "etapas"
    ]
    assert etapas["reenquadramento"] == {"ativa": True, "personalizada": False}

    # Etapa desconhecida não é aceita.
    _concluir_jobs(app)
    assert (
        client.put(caminho, json={"etapas": {"inventada": True}}, headers=AUTH).status_code == 422
    )

    # Cada troca aceita refaz só a edição: um job de corte com `so_edicao` (422 não enfileira).
    with Session(engine) as session:
        jobs = session.scalars(select(Job).where(Job.kind == "cortar_silencios")).all()
        assert [j.payload for j in jobs] == [{"so_edicao": True}] * 2


def test_rf22_video_sem_transcricao_nao_refaz_etapas(app: FastAPI, tmp_path: Path) -> None:
    video = _video(tmp_path / "bruto.mp4")
    with Session(app.state.engine) as session:
        item = Item(source_path=str(video), file_hash="h", state="importado", created_at=T0)
        session.add(item)
        session.commit()
        item_id = item.id
    resposta = TestClient(app).put(
        f"/api/v1/videos/{item_id}/etapas", json={"etapas": {"legendas": True}}, headers=AUTH
    )
    assert resposta.status_code == 409


def test_rf22_legendas_entram_no_video_final(app: FastAPI, tmp_path: Path) -> None:
    item_id = _item_transcrito(app, tmp_path)
    engine = app.state.engine
    salva_etapas_do_item(engine, item_id, {ETAPA_LEGENDAS: True})
    pasta = tmp_path / "derivados"

    _rodar(app, KIND_LEGENDAR, criar_handler_legendar(engine, pasta), item_id, tmp_path)

    final = derivado_final(engine, item_id)
    assert final is not None
    assert final.kind == "legendado"
    assert Path(final.path).exists()
    assert Path(final.path).stat().st_size > 0


def test_rf22_etapa_desligada_tira_o_derivado(app: FastAPI, tmp_path: Path) -> None:
    item_id = _item_transcrito(app, tmp_path)
    engine = app.state.engine
    salva_etapas_do_item(engine, item_id, {ETAPA_LEGENDAS: True})
    pasta = tmp_path / "derivados"
    _rodar(app, KIND_LEGENDAR, criar_handler_legendar(engine, pasta), item_id, tmp_path)
    assert derivado_final(engine, item_id) is not None

    salva_etapas_do_item(engine, item_id, {ETAPA_LEGENDAS: False})
    _rodar(app, KIND_LEGENDAR, criar_handler_legendar(engine, pasta), item_id, tmp_path)

    assert derivado_final(engine, item_id) is None
    with Session(engine) as session:
        assert session.scalars(select(Derivative).where(Derivative.item_id == item_id)).all() == []


def test_rf22_troca_de_etapas_nao_chama_metadados(app: FastAPI, tmp_path: Path) -> None:
    engine = app.state.engine
    fila = JobQueue(engine)
    item_id = _item_transcrito(app, tmp_path)
    passa = depois_da_legendagem(fila, lambda ctx: None, ["youtube"])
    contexto = JobContext(
        job_id=0, item_id=item_id, kind=KIND_LEGENDAR, attempts=1,
        payload={"so_edicao": True}, _queue=fila,
    )  # fmt: skip

    passa(contexto)

    with Session(engine) as session:
        kinds = [j.kind for j in session.scalars(select(Job)).all()]
    assert kinds == ["gerar_thumbnails"]
    assert settings_store.valor(engine, "captions_enabled") == "false"
    assert etapas_do_item(engine, item_id)[ETAPA_REENQUADRAMENTO]["ativa"] is False

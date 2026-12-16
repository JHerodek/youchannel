"""Aceite da Fase 2 (F2-4-T07): RNF-02, RNF-08 e RNF-12, com mídia gerada pelo FFmpeg."""

from __future__ import annotations

import subprocess
import time
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from functools import partial
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import Account, Base, Item, Job, Publication
from youchannel_engine.db.session import create_sqlite_engine
from youchannel_engine.jobs.queue import JobQueue
from youchannel_engine.main import create_app
from youchannel_engine.pipeline.importer.importar import importar_caminhos
from youchannel_engine.pipeline.importer.probe import probe_media
from youchannel_engine.scheduler.dispatch import AGENDADO, ENFILEIRADA, enfileira_vencidas

TOKEN = "token-de-teste-da-sessao"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
AGORA = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)


@pytest.fixture
def app(tmp_path: Path) -> Iterator[FastAPI]:
    migrate_database(tmp_path / "dados")
    aplicacao = create_app(Settings(port=8765, session_token=TOKEN, data_dir=tmp_path / "dados"))
    yield aplicacao
    aplicacao.state.engine.dispose()


@pytest.fixture
def banco(tmp_path: Path) -> Iterator[Engine]:
    engine = create_sqlite_engine(tmp_path / "d.db")
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


def test_rnf02_primeira_pagina_com_500_jobs_responde_em_200_ms(app: FastAPI) -> None:
    fila: JobQueue = app.state.queue
    for indice in range(500):
        fila.enqueue(None, "transcrever", {"n": indice}, now=AGORA)
    cliente = TestClient(app)

    inicio = time.perf_counter()
    resposta = cliente.get("/api/v1/jobs?limit=100", headers=AUTH)
    decorrido_ms = (time.perf_counter() - inicio) * 1000

    assert resposta.status_code == 200
    assert resposta.json()["total"] == 500
    assert len(resposta.json()["items"]) == 100
    assert decorrido_ms <= 200, f"listagem levou {decorrido_ms:.0f} ms"


def test_rnf08_publica_no_horario_com_atraso_de_ate_2_min(banco: Engine) -> None:
    # Rede sem agendamento nativo: o job entra na fila no horário, e o atraso é medido nele.
    horario = AGORA
    with Session(banco) as session:
        item = Item(source_path="bruto.mp4", file_hash="d" * 64, state="pronto", warnings=[])
        session.add(item)
        session.flush()
        conta = Account(
            network="tiktok",
            display_name="Conta de teste",
            external_id="ext-tiktok",
            state="conectada",
            created_at=AGORA,
        )
        session.add(conta)
        session.flush()
        publicacao = Publication(
            item_id=item.id,
            account_id=conta.id,
            derivative_id=None,
            metadata_id=None,
            network="tiktok",
            scheduled_for=horario,
            state=AGENDADO,
            created_at=AGORA,
            updated_at=AGORA,
        )
        session.add(publicacao)
        session.commit()
        pid = publicacao.id

    fila = JobQueue(banco)
    enfileiradas = enfileira_vencidas(banco, fila, horario + timedelta(minutes=2))

    assert enfileiradas == [pid]
    with Session(banco) as session:
        atual = session.get(Publication, pid)
        assert atual is not None and atual.state == ENFILEIRADA
    with Session(banco) as session:
        job = session.scalars(select(Job).where(Job.kind == "publicar")).one()
        assert job.payload is not None
        # Atraso em relação ao horário agendado: 2 min, no limite do RNF-08.
        assert job.payload["atraso_s"] == 120


def _video_de_15_min(caminho: Path) -> Path:
    # Vídeo sintético de exatamente 15 min em resolução mínima e 1 quadro por segundo.
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-i", "testsrc=size=64x48:rate=1:duration=900",
            "-c:v", "mpeg4", "-pix_fmt", "yuv420p", str(caminho),
        ],
        check=True,
        timeout=300,
        capture_output=True,
    )  # fmt: skip
    return caminho


def test_rnf12_video_de_15_min_entra_na_fila_sem_falhar(banco: Engine, tmp_path: Path) -> None:
    video = _video_de_15_min(tmp_path / "quinze-minutos.mp4")

    resultado = importar_caminhos(banco, [str(video)], partial(probe_media, ffprobe="ffprobe"))

    assert len(resultado.item_ids) == 1
    with Session(banco) as session:
        item = session.get(Item, resultado.item_ids[0])
        assert item is not None
        assert item.state == "importado"
        assert item.duration_ms is not None and abs(item.duration_ms - 900_000) <= 1_000

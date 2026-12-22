"""R13-05: vídeo sem duração no cabeçalho (WebM gravado em fluxo) ainda é transcrito (RF-03)."""

from __future__ import annotations

import subprocess
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import Item, Job
from youchannel_engine.db.session import create_sqlite_engine, database_path
from youchannel_engine.jobs.queue import JobQueue, JobState
from youchannel_engine.jobs.worker import Worker
from youchannel_engine.pipeline.importer.probe import probe_media
from youchannel_engine.pipeline.transcribe.handler import criar_handler_transcrever
from youchannel_engine.pipeline.transcribe.whisper import make_whisper_transcriber, model_dir

T0 = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)


class ModeloFalso:
    def transcribe(self, caminho: str, **kwargs: Any) -> tuple[list[Any], Any]:
        seg = SimpleNamespace(start=0.0, end=0.5, text="oi", words=[])
        return [seg], SimpleNamespace(language="pt")


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    migrate_database(tmp_path / "dados")
    eng = create_sqlite_engine(database_path(tmp_path / "dados"))
    yield eng
    eng.dispose()


def _webm_em_fluxo(tmp_path: Path, com_audio: bool) -> Path:
    """Gravado em um pipe, o FFmpeg não volta ao início para escrever a duração."""
    entradas = ["-f", "lavfi", "-i", "testsrc=duration=1:size=64x64:rate=5"]
    if com_audio:
        entradas += ["-f", "lavfi", "-i", "sine=duration=1", "-c:a", "libopus"]
    saida = subprocess.run(
        ["ffmpeg", "-v", "error", *entradas, "-c:v", "libvpx", "-f", "webm", "-"],
        check=True,
        capture_output=True,
        timeout=60,
    ).stdout
    video = tmp_path / "fluxo.webm"
    video.write_bytes(saida)
    assert probe_media(video).duration_ms is None  # o importador aceita assim mesmo
    return video


def _transcreve(engine: Engine, tmp_path: Path, video: Path) -> Job:
    model_dir(tmp_path, "small").mkdir(parents=True)
    transcriber = make_whisper_transcriber(
        tmp_path, "small", model_factory=lambda _c: ModeloFalso()
    )
    with Session(engine) as session:
        item = Item(source_path=str(video), file_hash="h", state="importado", created_at=T0)
        session.add(item)
        session.commit()
        item_id = item.id
    fila = JobQueue(engine)
    job_id = fila.enqueue(item_id, "transcrever", now=T0)
    Worker(fila, {"transcrever": criar_handler_transcrever(engine, transcriber)}).process_next(T0)
    with Session(engine) as session:
        job = session.get(Job, job_id)
        assert job is not None
        session.expunge(job)
        return job


def test_r13_05_rf03_video_sem_duracao_e_transcrito(engine: Engine, tmp_path: Path) -> None:
    job = _transcreve(engine, tmp_path, _webm_em_fluxo(tmp_path, com_audio=True))

    assert job.state == JobState.CONCLUIDO, job.error


def test_r13_05_video_sem_duracao_e_sem_audio_falha_como_sem_fala(
    engine: Engine, tmp_path: Path
) -> None:
    job = _transcreve(engine, tmp_path, _webm_em_fluxo(tmp_path, com_audio=False))

    assert job.state == JobState.FALHOU
    assert "sem fala" in (job.error or "")


def test_r13_05_arquivo_ilegivel_continua_falhando_sem_dizer_sem_fala(
    engine: Engine, tmp_path: Path
) -> None:
    video = tmp_path / "quebrado.webm"
    video.write_bytes(b"isto nao e um video")

    job = _transcreve(engine, tmp_path, video)

    assert job.state == JobState.FALHOU
    assert "faixa de vídeo" in (job.error or "")

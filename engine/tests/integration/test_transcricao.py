"""Transcrição local (F2-2-T02, RF-03, RN-01) com transcritor falso injetado."""

from __future__ import annotations

import os
import socket
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import Item, Job, Setting, Transcript
from youchannel_engine.db.session import create_sqlite_engine, database_path
from youchannel_engine.jobs.queue import JobQueue, JobState
from youchannel_engine.jobs.worker import Worker
from youchannel_engine.pipeline.transcribe.handler import criar_handler_transcrever
from youchannel_engine.pipeline.transcribe.types import (
    ModelNotAvailableError,
    Segment,
    TranscriptResult,
    Word,
)
from youchannel_engine.pipeline.transcribe.whisper import make_whisper_transcriber, model_dir

T0 = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)

FALSA = TranscriptResult(
    language="pt",
    segments=[
        Segment(0.0, 1.5, "Olá pessoal", [Word(0.0, 0.6, "Olá"), Word(0.6, 1.5, "pessoal")]),
        Segment(1.5, 3.0, "bem-vindos", [Word(1.5, 3.0, "bem-vindos")]),
    ],
)


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    migrate_database(tmp_path / "dados")
    eng = create_sqlite_engine(database_path(tmp_path / "dados"))
    yield eng
    eng.dispose()


def _item(engine: Engine) -> int:
    with Session(engine) as session:
        item = Item(source_path="/v/a.mp4", file_hash="h", state="importado", created_at=T0)
        session.add(item)
        session.commit()
        return item.id


def _roda(engine: Engine, item_id: int, transcriber: Any) -> Job:
    fila = JobQueue(engine)
    job_id = fila.enqueue(item_id, "transcrever", now=T0)
    Worker(fila, {"transcrever": criar_handler_transcrever(engine, transcriber)}).process_next(T0)
    with Session(engine) as session:
        job = session.get(Job, job_id)
        assert job is not None
        session.expunge(job)
        return job


def test_rf03_segmentos_e_palavras(engine: Engine) -> None:
    item_id = _item(engine)

    job = _roda(engine, item_id, lambda _video, _idioma: FALSA)

    assert job.state == JobState.CONCLUIDO
    with Session(engine) as session:
        transcricao = session.scalars(select(Transcript)).one()
        assert transcricao.language == "pt"
        assert transcricao.text == "Olá pessoal bem-vindos"
        assert transcricao.segments[0] == {
            "start": 0.0,
            "end": 1.5,
            "text": "Olá pessoal",
            "words": [
                {"start": 0.0, "end": 0.6, "text": "Olá"},
                {"start": 0.6, "end": 1.5, "text": "pessoal"},
            ],
        }
        assert session.get(Item, item_id).state == "transcrito"  # type: ignore[union-attr]


def test_rf03_idioma_fixo_ou_automatico(engine: Engine) -> None:
    idiomas: list[str | None] = []

    def registra(_video: Path, idioma: str | None) -> TranscriptResult:
        idiomas.append(idioma)
        return FALSA

    _roda(engine, _item(engine), registra)
    with Session(engine) as session:
        session.add(Setting(key="transcription_language", value="en"))
        session.commit()
    _roda(engine, _item(engine), registra)

    assert idiomas == [None, "en"]


def test_rf03_retentativa_substitui_a_transcricao(engine: Engine) -> None:
    item_id = _item(engine)

    _roda(engine, item_id, lambda _v, _i: FALSA)
    _roda(engine, item_id, lambda _v, _i: FALSA)

    with Session(engine) as session:
        assert len(session.scalars(select(Transcript)).all()) == 1


def test_fc1_t20_video_sem_audio_falha_e_nao_segue_a_cadeia(engine: Engine) -> None:
    from youchannel_engine.jobs.chain import depois_da_transcricao

    item_id = _item(engine)
    fila = JobQueue(engine)
    job_id = fila.enqueue(item_id, "transcrever", now=T0)
    vazia = TranscriptResult(language="en", segments=[])
    handler = depois_da_transcricao(fila, criar_handler_transcrever(engine, lambda _v, _i: vazia))

    Worker(fila, {"transcrever": handler}).process_next(T0)

    with Session(engine) as session:
        job = session.get(Job, job_id)
        assert job is not None
        assert job.state == JobState.FALHOU
        assert "sem fala" in (job.error or "")
        assert session.scalars(select(Transcript)).all() == []
        item = session.get(Item, item_id)
        assert item is not None
        assert item.state == "importado"
        assert session.scalars(select(Job).where(Job.id != job_id)).all() == []


def test_fc2_t09_video_sem_trilha_de_audio_falha_com_mensagem_de_sem_fala(
    engine: Engine, tmp_path: Path
) -> None:
    import subprocess

    video = tmp_path / "mudo.mp4"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=duration=1:size=64x64:rate=5"]
        + ["-pix_fmt", "yuv420p", str(video), "-y"],
        check=True,
        timeout=60,
    )
    alvo = model_dir(tmp_path, "small")
    alvo.mkdir(parents=True)

    class ModeloSemAudio:
        def transcribe(self, caminho: str, **kwargs: Any) -> Any:
            # O decode_audio do faster-whisper quebra assim num arquivo sem trilha de áudio.
            raise IndexError("tuple index out of range")

    transcribe = make_whisper_transcriber(
        tmp_path, "small", model_factory=lambda _c: ModeloSemAudio()
    )
    with Session(engine) as session:
        item = Item(source_path=str(video), file_hash="m", state="importado", created_at=T0)
        session.add(item)
        session.commit()
        item_id = item.id

    job = _roda(engine, item_id, transcribe)

    assert job.state == JobState.FALHOU
    assert "sem fala" in (job.error or "")
    assert "index" not in (job.error or "").lower()


def test_rn01_sem_rede_na_transcricao(engine: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    def sem_rede(*_a: Any, **_k: Any) -> None:
        raise AssertionError("acesso à rede durante a transcrição (RN-01)")

    monkeypatch.setattr(socket.socket, "connect", sem_rede)
    monkeypatch.setattr(socket, "create_connection", sem_rede)
    item_id = _item(engine)

    job = _roda(engine, item_id, lambda _v, _i: FALSA)

    assert job.state == JobState.CONCLUIDO


def test_rn01_whisper_so_le_modelo_local(tmp_path: Path) -> None:
    alvo = model_dir(tmp_path, "small")
    alvo.mkdir(parents=True)
    carregados: list[str] = []

    class ModeloFalso:
        def transcribe(self, caminho: str, **kwargs: Any) -> tuple[list[Any], Any]:
            assert kwargs["word_timestamps"] is True
            palavra = SimpleNamespace(start=0.0, end=0.5, word=" oi ")
            seg = SimpleNamespace(start=0.0, end=0.5, text=" oi ", words=[palavra])
            return [seg], SimpleNamespace(language="pt")

    def fabrica(caminho: str) -> ModeloFalso:
        carregados.append(caminho)
        return ModeloFalso()

    transcribe = make_whisper_transcriber(tmp_path, "small", model_factory=fabrica)
    resultado = transcribe(Path("v.mp4"), None)
    transcribe(Path("v.mp4"), None)

    assert carregados == [str(alvo)]  # carregado uma vez, de pasta local
    assert resultado.language == "pt"
    assert resultado.segments[0].text == "oi"
    assert resultado.segments[0].words == [Word(0.0, 0.5, "oi")]


def test_rf03_modelo_ausente_falha_com_mensagem(engine: Engine, tmp_path: Path) -> None:
    transcribe = make_whisper_transcriber(tmp_path / "sem-modelos")
    item_id = _item(engine)

    job = _roda(engine, item_id, transcribe)

    assert job.state == JobState.FALHOU
    assert "Baixe-o nas Configurações" in (job.error or "")
    with pytest.raises(ModelNotAvailableError):
        transcribe(Path("v.mp4"), None)


def test_rf03_job_sem_item_falha(engine: Engine) -> None:
    fila = JobQueue(engine)
    job_id = fila.enqueue(None, "transcrever", now=T0)

    Worker(
        fila, {"transcrever": criar_handler_transcrever(engine, lambda _v, _i: FALSA)}
    ).process_next(T0)

    with Session(engine) as session:
        assert session.get(Job, job_id).state == JobState.FALHOU  # type: ignore[union-attr]


@pytest.mark.slow
def test_rf03_transcricao_real(tmp_path: Path) -> None:
    pasta = os.environ.get("YOUCHANNEL_TEST_WHISPER_DIR")
    if not pasta:
        pytest.skip("defina YOUCHANNEL_TEST_WHISPER_DIR com a pasta que contém faster-whisper-tiny")
    import subprocess

    wav = tmp_path / "s.wav"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=duration=2", str(wav)],
        check=True,
        timeout=60,
    )
    resultado = make_whisper_transcriber(Path(pasta), "tiny")(wav, None)
    assert resultado.language


def test_fc3_t04_transcricao_usa_o_ffmpeg_configurado(
    engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Com o ffmpeg fora do PATH, a checagem de áudio usa o caminho configurado."""
    import shutil
    import subprocess

    from youchannel_engine.main import _transcritor_da_configuracao

    ffmpeg = shutil.which("ffmpeg")
    assert ffmpeg is not None
    video = tmp_path / "v.mp4"
    subprocess.run(
        [ffmpeg, "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc=duration=1:size=64x64:rate=5",
         "-f", "lavfi", "-i", "sine=duration=1", "-shortest", str(video)],
        check=True,
        timeout=60,
    )  # fmt: skip
    (tmp_path / "models" / "faster-whisper-small").mkdir(parents=True)

    class ModeloFalso:
        def transcribe(self, caminho: str, **kwargs: Any) -> tuple[list[Any], Any]:
            return [], SimpleNamespace(language="pt")

    monkeypatch.setenv("PATH", str(tmp_path / "sem-binarios"))

    # O adaptador entrega o caminho configurado à checagem de áudio.
    direto = make_whisper_transcriber(
        tmp_path / "models", "small", model_factory=lambda _c: ModeloFalso(), ffmpeg=ffmpeg
    )
    assert direto(video, None).language == "pt"

    # O main entrega settings.ffmpeg ao adaptador.
    recebidos: dict[str, Any] = {}

    def fabrica_falsa(*_args: Any, **kwargs: Any) -> Any:
        recebidos.update(kwargs)
        return direto

    monkeypatch.setattr("youchannel_engine.main.make_whisper_transcriber", fabrica_falsa)
    transcreve = _transcritor_da_configuracao(engine, tmp_path / "models", ffmpeg=ffmpeg)
    transcreve(video, None)
    assert recebidos["ffmpeg"] == ffmpeg

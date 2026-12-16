"""Corte de silêncios (RF-18) com FFmpeg real e vídeo sintético de 7 s com 3 s de silêncio.

Nada chama rede nem Whisper: a transcrição é gravada direto no banco. O bruto não muda (RN-05).
"""

from __future__ import annotations

import subprocess
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import Derivative, Item, Job, Setting, Transcript
from youchannel_engine.db.session import create_sqlite_engine, database_path
from youchannel_engine.jobs.queue import JobQueue, JobState
from youchannel_engine.jobs.worker import Worker
from youchannel_engine.pipeline.edit.handler import criar_handler_cortar_silencios

T0 = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)
TOLERANCIA_S = 0.3
KIND = "cortar_silencios"


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    migrate_database(tmp_path / "dados")
    eng = create_sqlite_engine(database_path(tmp_path / "dados"))
    yield eng
    eng.dispose()


def _ffmpeg(*argumentos: str) -> None:
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", *argumentos], check=True, timeout=120, capture_output=True
    )


def _video_com_silencio(caminho: Path) -> Path:
    """7 s: tom de 2 s, silêncio de 3 s, tom de 2 s."""
    _ffmpeg(
        "-f", "lavfi", "-i", "testsrc=size=160x120:rate=10:duration=7",
        "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
        "-t", "3", "-f", "lavfi", "-i", "anullsrc=r=16000:cl=mono",
        "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
        "-filter_complex", "[1:a][2:a][3:a]concat=n=3:v=0:a=1[a]",
        "-map", "0:v", "-map", "[a]", "-c:v", "mpeg4", "-pix_fmt", "yuv420p", "-c:a", "aac",
        str(caminho),
    )  # fmt: skip
    return caminho


def _video_so_com_tom(caminho: Path) -> Path:
    _ffmpeg(
        "-f", "lavfi", "-i", "testsrc=size=160x120:rate=10:duration=2",
        "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
        "-map", "0:v", "-map", "1:a", "-c:v", "mpeg4", "-pix_fmt", "yuv420p", "-c:a", "aac",
        str(caminho),
    )  # fmt: skip
    return caminho


def _duracao(caminho: Path) -> float:
    saida = subprocess.run(
        [
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "csv=p=0", str(caminho),
        ],
        check=True, timeout=60, capture_output=True, text=True,
    )  # fmt: skip
    return float(saida.stdout.strip())


def _item(engine: Engine, video: Path, segmentos: list[dict[str, object]] | None = None) -> int:
    with Session(engine) as session:
        item = Item(source_path=str(video), file_hash="h", state="transcrito", created_at=T0)
        session.add(item)
        session.flush()
        if segmentos is not None:
            session.add(
                Transcript(
                    item_id=item.id, language="pt", text="", segments=segmentos, created_at=T0
                )
            )
        session.commit()
        return item.id


def _configura(engine: Engine, ativo: bool) -> None:
    with Session(engine) as session:
        session.merge(Setting(key="silence_cut_enabled", value="true" if ativo else "false"))
        session.commit()


def _roda(engine: Engine, item_id: int, pasta: Path) -> tuple[str, dict[str, object] | None]:
    fila = JobQueue(engine)
    job_id = fila.enqueue(item_id, KIND, now=T0)
    tipos = {KIND: criar_handler_cortar_silencios(engine, pasta)}
    Worker(fila, tipos).process_next(T0)
    return _estado(engine, job_id)


def _estado(engine: Engine, job_id: int) -> tuple[str, dict[str, object] | None]:
    with Session(engine) as session:
        job = session.get(Job, job_id)
        assert job is not None
        return job.state, job.result


def _derivados(engine: Engine, item_id: int) -> list[Derivative]:
    with Session(engine) as session:
        return list(
            session.scalars(
                select(Derivative).where(Derivative.item_id == item_id, Derivative.kind == "corte")
            ).all()
        )


def test_rf18_corta_3s(engine: Engine, tmp_path: Path) -> None:
    video = _video_com_silencio(tmp_path / "bruto.mp4")
    tamanho_bruto = video.stat().st_size
    item_id = _item(engine, video)
    _configura(engine, ativo=True)

    estado, resultado = _roda(engine, item_id, tmp_path / "derivados")

    assert estado == JobState.CONCLUIDO
    assert resultado is not None and resultado["cortado"] is True
    [derivado] = _derivados(engine, item_id)
    assert _duracao(Path(derivado.path)) == pytest.approx(7.0 - 3.0, abs=TOLERANCIA_S)
    assert abs(float(str(resultado["removido_s"])) - 3.0) <= TOLERANCIA_S
    # RN-05: o bruto continua no lugar e intacto.
    assert video.exists() and video.stat().st_size == tamanho_bruto


def test_rf18_transcricao_do_derivado_e_reajustada(engine: Engine, tmp_path: Path) -> None:
    video = _video_com_silencio(tmp_path / "bruto.mp4")
    segmentos = [
        {"start": 0.0, "end": 1.5, "text": "antes", "words": []},
        {"start": 5.5, "end": 6.8, "text": "depois", "words": []},
    ]
    item_id = _item(engine, video, segmentos)
    _configura(engine, ativo=True)

    _roda(engine, item_id, tmp_path / "derivados")

    [derivado] = _derivados(engine, item_id)
    novos = derivado.params["segments"]  # type: ignore[index]
    assert novos[0]["start"] == pytest.approx(0.0, abs=0.05)
    assert novos[0]["end"] == pytest.approx(1.5, abs=0.05)
    assert novos[1]["start"] == pytest.approx(2.5, abs=0.1)
    assert novos[1]["end"] == pytest.approx(3.8, abs=0.1)
    with Session(engine) as session:
        bruta = session.scalars(select(Transcript).where(Transcript.item_id == item_id)).one()
    assert bruta.segments[1]["start"] == 5.5  # a transcrição do bruto fica intacta


def test_rf18_desligado_por_padrao_nao_corta(engine: Engine, tmp_path: Path) -> None:
    video = _video_com_silencio(tmp_path / "bruto.mp4")
    item_id = _item(engine, video)

    estado, resultado = _roda(engine, item_id, tmp_path / "derivados")

    assert estado == JobState.CONCLUIDO
    assert resultado == {"cortado": False, "motivo": "etapa desligada"}
    assert _derivados(engine, item_id) == []


def test_rf18_sem_silencio_nao_cria_derivado(engine: Engine, tmp_path: Path) -> None:
    video = _video_so_com_tom(tmp_path / "tom.mp4")
    item_id = _item(engine, video)
    _configura(engine, ativo=True)

    estado, resultado = _roda(engine, item_id, tmp_path / "derivados")

    assert estado == JobState.CONCLUIDO
    assert resultado == {"cortado": False, "motivo": "sem silêncio"}
    assert _derivados(engine, item_id) == []


def test_rf18_arquivo_ilegivel_vira_retentativa(engine: Engine, tmp_path: Path) -> None:
    item_id = _item(engine, tmp_path / "nao-existe.mp4")
    _configura(engine, ativo=True)

    estado, _ = _roda(engine, item_id, tmp_path / "derivados")

    assert estado != JobState.CONCLUIDO
    assert _derivados(engine, item_id) == []

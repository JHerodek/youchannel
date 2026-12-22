"""R14-02: sem `Duration` no cabeçalho, corte, reenquadramento e quadros ainda funcionam.

Vídeo WebM gravado em fluxo (RF-18, RF-19, RF-20). O reenquadramento usa amostras injetadas no
lugar do detector de rosto, que não é o que se testa aqui.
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
from youchannel_engine.db.models import Derivative, Item, ItemMetadata, Job, Setting
from youchannel_engine.db.session import create_sqlite_engine, database_path
from youchannel_engine.jobs.queue import JobQueue, JobState
from youchannel_engine.jobs.worker import Handler, Worker
from youchannel_engine.pipeline.edit import reframe
from youchannel_engine.pipeline.edit.handler import criar_handler_cortar_silencios
from youchannel_engine.pipeline.edit.handler_reenquadrar import criar_handler_reenquadrar
from youchannel_engine.pipeline.thumbnails.handler import criar_handler_thumbnails

T0 = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)
CLUSTER_DO_MATROSKA = bytes.fromhex("1F43B675")


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    migrate_database(tmp_path / "dados")
    eng = create_sqlite_engine(database_path(tmp_path / "dados"))
    yield eng
    eng.dispose()


@pytest.fixture(autouse=True)
def _rosto_falso(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(reframe, "_amostra_rostos", lambda *_: [(0.0, 0.5), (1.0, 0.5)])


def _webm_em_fluxo(tmp_path: Path) -> Path:
    """4 s (tom, 2 s de silêncio, tom). Gravado em um pipe, fica sem duração no cabeçalho."""
    saida = subprocess.run(
        [
            "ffmpeg", "-v", "error",
            "-f", "lavfi", "-i", "testsrc=size=320x180:rate=10:duration=4",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=4",
            "-af", "volume=0:enable='between(t,1,3)'",
            "-c:v", "libvpx", "-c:a", "libopus", "-f", "webm", "-",
        ],
        check=True, capture_output=True, timeout=120,
    ).stdout  # fmt: skip
    video = tmp_path / "fluxo.webm"
    video.write_bytes(saida)
    informacao = subprocess.run(
        ["ffmpeg", "-hide_banner", "-i", str(video)], capture_output=True, text=True, timeout=60
    ).stderr
    assert "Duration: N/A" in informacao
    return video


def _webm_so_com_cabecalho(tmp_path: Path) -> Path:
    """Faixas declaradas e nenhum pacote: não há de onde tirar a duração."""
    dados = _webm_em_fluxo(tmp_path).read_bytes()
    video = tmp_path / "vazio.webm"
    # Sem o identificador do primeiro Cluster o FFmpeg nem abre o arquivo.
    video.write_bytes(dados[: dados.index(CLUSTER_DO_MATROSKA) + len(CLUSTER_DO_MATROSKA)])
    return video


def _item(engine: Engine, video: Path) -> int:
    with Session(engine) as session:
        for chave in ("silence_cut_enabled", "reframe_enabled", "thumbnails_enabled"):
            session.merge(Setting(key=chave, value="true"))
        item = Item(source_path=str(video), file_hash="h", state="transcrito", created_at=T0)
        session.add(item)
        session.flush()
        session.add(
            ItemMetadata(
                item_id=item.id, network="youtube", title="Título", description="",
                hashtags=[], tags=[], adjusted=False, created_at=T0,
            )
        )  # fmt: skip
        session.commit()
        return item.id


def _roda(engine: Engine, item_id: int, kind: str, handler: Handler) -> Job:
    fila = JobQueue(engine)
    job_id = fila.enqueue(item_id, kind, now=T0)
    Worker(fila, {kind: handler}).process_next(T0)
    with Session(engine) as session:
        job = session.get(Job, job_id)
        assert job is not None
        session.expunge(job)
        return job


def _derivados(engine: Engine, item_id: int, kind: str) -> list[Derivative]:
    with Session(engine) as session:
        return list(
            session.scalars(
                select(Derivative).where(Derivative.item_id == item_id, Derivative.kind == kind)
            ).all()
        )


def test_r14_02_rf18_corta_silencio_de_video_sem_duracao(engine: Engine, tmp_path: Path) -> None:
    item_id = _item(engine, _webm_em_fluxo(tmp_path))

    job = _roda(
        engine,
        item_id,
        "cortar_silencios",
        criar_handler_cortar_silencios(engine, tmp_path / "derivados"),
    )

    assert job.state == JobState.CONCLUIDO, job.error
    [corte] = _derivados(engine, item_id, "corte")
    assert corte.params is not None
    assert corte.params["duracao_original_s"] == pytest.approx(4.0, abs=0.2)
    assert corte.params["duracao_cortada_s"] == pytest.approx(2.0, abs=0.3)


def test_r14_02_rf19_reenquadra_video_sem_duracao(engine: Engine, tmp_path: Path) -> None:
    item_id = _item(engine, _webm_em_fluxo(tmp_path))
    with Session(engine) as session:
        session.merge(Setting(key="silence_cut_enabled", value="false"))
        session.commit()

    job = _roda(
        engine,
        item_id,
        "reenquadrar",
        criar_handler_reenquadrar(engine, tmp_path / "derivados"),
    )

    assert job.state == JobState.CONCLUIDO, job.error
    [derivado] = _derivados(engine, item_id, "reenquadrado")
    assert reframe.le_cabecalho(Path(derivado.path)).duracao == pytest.approx(4.0, abs=0.2)


def test_r14_02_rf20_gera_quadros_de_video_sem_duracao(engine: Engine, tmp_path: Path) -> None:
    item_id = _item(engine, _webm_em_fluxo(tmp_path))

    job = _roda(
        engine, item_id, "gerar_thumbnails", criar_handler_thumbnails(engine, tmp_path / "thumbs")
    )

    assert job.state == JobState.CONCLUIDO, job.error
    quadros = _derivados(engine, item_id, "thumbnail")
    instantes = sorted(q.params["tempo_s"] for q in quadros if q.params is not None)
    assert instantes == pytest.approx([0.8, 2.0, 3.2], abs=0.2)


@pytest.mark.parametrize("kind", ["cortar_silencios", "reenquadrar", "gerar_thumbnails"])
def test_r14_02_sem_fonte_de_duracao_falha_sem_retentativa(
    engine: Engine, tmp_path: Path, kind: str
) -> None:
    item_id = _item(engine, _webm_so_com_cabecalho(tmp_path))
    criadores = {
        "cortar_silencios": criar_handler_cortar_silencios,
        "reenquadrar": criar_handler_reenquadrar,
        "gerar_thumbnails": criar_handler_thumbnails,
    }

    job = _roda(engine, item_id, kind, criadores[kind](engine, tmp_path / "saida"))

    assert job.state == JobState.FALHOU
    assert job.next_run_at is None  # sem nova tentativa marcada
    assert "descobrir a duração" in (job.error or "")

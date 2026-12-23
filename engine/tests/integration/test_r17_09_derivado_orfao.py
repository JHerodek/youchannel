"""R17-09: desligar legendas ou 9:16 apaga também o arquivo do derivado (RN-05, RF-21).

A limpeza só remove arquivo que ainda tem linha em `derivatives`. Vídeo sintético do FFmpeg.
"""

from __future__ import annotations

import subprocess
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import Derivative, Item, Job
from youchannel_engine.db.session import create_sqlite_engine, database_path
from youchannel_engine.jobs.queue import JobQueue, JobState
from youchannel_engine.jobs.worker import Handler, Worker
from youchannel_engine.pipeline.edit.etapas import (
    ETAPA_LEGENDAS,
    ETAPA_REENQUADRAMENTO,
    salva_etapas_do_item,
)
from youchannel_engine.pipeline.edit.handler_legendas import criar_handler_legendar
from youchannel_engine.pipeline.edit.handler_reenquadrar import criar_handler_reenquadrar

CriarHandler = Callable[[Engine, Path], Handler]

CASOS = [
    pytest.param(ETAPA_LEGENDAS, "legendado", "legendado", criar_handler_legendar, id="legendas"),
    pytest.param(
        ETAPA_REENQUADRAMENTO, "reenquadrado", "9x16", criar_handler_reenquadrar, id="9x16"
    ),
]


@pytest.fixture
def banco(tmp_path: Path) -> Iterator[Engine]:
    migrate_database(tmp_path / "dados")
    engine = create_sqlite_engine(database_path(tmp_path / "dados"))
    yield engine
    engine.dispose()


def _video(caminho: Path) -> Path:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-i", "testsrc=s=160x90:d=1:r=10",
            "-c:v", "mpeg4", "-pix_fmt", "yuv420p", str(caminho),
        ],
        check=True, timeout=120, capture_output=True,
    )  # fmt: skip
    return caminho


def _item_com_derivado(engine: Engine, bruto: Path, kind: str, derivado: Path) -> int:
    with Session(engine) as session:
        item = Item(
            source_path=str(bruto),
            file_hash="h",
            state="transcrito",
            created_at=datetime(2026, 12, 22, tzinfo=UTC),
        )
        session.add(item)
        session.flush()
        session.add(Derivative(item_id=item.id, kind=kind, path=str(derivado), params={}))
        session.commit()
        return item.id


def _desliga_e_roda(
    engine: Engine, item_id: int, etapa: str, criar: CriarHandler, pasta: Path
) -> None:
    salva_etapas_do_item(engine, item_id, {etapa: False})
    fila = JobQueue(engine)
    job_id = fila.enqueue(item_id, "edicao")
    Worker(fila, {"edicao": criar(engine, pasta)}).process_next()
    with Session(engine) as session:
        job = session.get(Job, job_id)
        assert job is not None and job.state == JobState.CONCLUIDO, job.error if job else job


def _linhas(engine: Engine, item_id: int) -> list[Derivative]:
    with Session(engine) as session:
        return list(session.scalars(select(Derivative).where(Derivative.item_id == item_id)))


@pytest.mark.parametrize(("etapa", "kind", "sufixo", "criar"), CASOS)
def test_r17_09_etapa_desligada_apaga_linha_e_arquivo(
    banco: Engine, tmp_path: Path, etapa: str, kind: str, sufixo: str, criar: CriarHandler
) -> None:
    pasta = tmp_path / "derivados"
    bruto = _video(tmp_path / "bruto.mp4")
    derivado = _video(pasta / f"item-1-{sufixo}.mp4")
    item_id = _item_com_derivado(banco, bruto, kind, derivado)

    _desliga_e_roda(banco, item_id, etapa, criar, pasta)

    assert _linhas(banco, item_id) == []
    assert not derivado.exists()
    assert bruto.exists()
    assert pasta.is_dir()


@pytest.mark.parametrize(("etapa", "kind", "sufixo", "criar"), CASOS)
def test_r17_09_arquivo_ja_ausente_nao_gera_erro(
    banco: Engine, tmp_path: Path, etapa: str, kind: str, sufixo: str, criar: CriarHandler
) -> None:
    pasta = tmp_path / "derivados"
    pasta.mkdir()
    bruto = _video(tmp_path / "bruto.mp4")
    item_id = _item_com_derivado(banco, bruto, kind, pasta / f"item-1-{sufixo}.mp4")

    _desliga_e_roda(banco, item_id, etapa, criar, pasta)

    assert _linhas(banco, item_id) == []


@pytest.mark.parametrize(("etapa", "kind", "sufixo", "criar"), CASOS)
def test_r17_09_nao_apaga_arquivo_fora_da_pasta_de_derivados(
    banco: Engine, tmp_path: Path, etapa: str, kind: str, sufixo: str, criar: CriarHandler
) -> None:
    pasta = tmp_path / "derivados"
    pasta.mkdir()
    bruto = _video(tmp_path / "bruto.mp4")
    fora = _video(tmp_path / "outra" / f"item-1-{sufixo}.mp4")
    # `..` no meio do caminho não pode fazê-lo parecer de dentro da pasta.
    item_id = _item_com_derivado(banco, bruto, kind, pasta / ".." / "outra" / fora.name)

    _desliga_e_roda(banco, item_id, etapa, criar, pasta)

    assert _linhas(banco, item_id) == []
    assert fora.exists()

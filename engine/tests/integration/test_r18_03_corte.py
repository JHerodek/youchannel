"""R18-03: corte desligado apaga o derivado, notação científica e órfãos aninhados.

Vídeo sintético do FFmpeg; nada de mídia real (RN-05, RF-18, RF-21).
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
from youchannel_engine.db.models import Derivative, Item, Job
from youchannel_engine.db.session import create_sqlite_engine, database_path
from youchannel_engine.jobs.queue import JobQueue, JobState
from youchannel_engine.jobs.worker import Worker
from youchannel_engine.pipeline.edit.etapas import ETAPA_CORTE, salva_etapas_do_item
from youchannel_engine.pipeline.edit.handler import criar_handler_cortar_silencios
from youchannel_engine.pipeline.edit.silence import apagar_parciais_orfaos, interpreta_silencios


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


def _desliga_e_roda(engine: Engine, bruto: Path, derivado: Path, pasta: Path) -> list[Derivative]:
    """Cria o item com um derivado de corte, desliga a etapa, roda o job e devolve as linhas."""
    with Session(engine) as session:
        item = Item(
            source_path=str(bruto),
            file_hash="h",
            state="transcrito",
            created_at=datetime(2026, 12, 22, tzinfo=UTC),
        )
        session.add(item)
        session.flush()
        session.add(Derivative(item_id=item.id, kind="corte", path=str(derivado), params={}))
        session.commit()
        item_id = item.id
    salva_etapas_do_item(engine, item_id, {ETAPA_CORTE: False})
    fila = JobQueue(engine)
    job_id = fila.enqueue(item_id, "edicao")
    Worker(fila, {"edicao": criar_handler_cortar_silencios(engine, pasta)}).process_next()
    with Session(engine) as session:
        job = session.get(Job, job_id)
        assert job is not None and job.state == JobState.CONCLUIDO, job.error if job else job
        return list(session.scalars(select(Derivative).where(Derivative.item_id == item_id)))


def test_r18_03_corte_desligado_apaga_linha_e_arquivo(banco: Engine, tmp_path: Path) -> None:
    pasta = tmp_path / "derivados"
    bruto = _video(tmp_path / "bruto.mp4")
    derivado = _video(pasta / "item-1-sem-silencios.mp4")

    assert _desliga_e_roda(banco, bruto, derivado, pasta) == []
    assert not derivado.exists()
    assert bruto.exists()


def test_r18_03_arquivo_ja_ausente_nao_gera_erro(banco: Engine, tmp_path: Path) -> None:
    pasta = tmp_path / "derivados"
    pasta.mkdir()
    bruto = _video(tmp_path / "bruto.mp4")

    assert _desliga_e_roda(banco, bruto, pasta / "item-1-sem-silencios.mp4", pasta) == []


def test_r18_03_nao_apaga_arquivo_fora_da_pasta_de_derivados(banco: Engine, tmp_path: Path) -> None:
    pasta = tmp_path / "derivados"
    pasta.mkdir()
    bruto = _video(tmp_path / "bruto.mp4")
    fora = _video(tmp_path / "outra" / "item-1-sem-silencios.mp4")

    assert _desliga_e_roda(banco, bruto, fora, pasta) == []
    assert fora.exists()


def test_r18_03_silencio_em_notacao_cientifica() -> None:
    saida = (
        "[silencedetect @ 0x1] silence_start: 6.25e-05\n"
        "[silencedetect @ 0x1] silence_end: 3 | silence_duration: 2.99994\n"
        "[silencedetect @ 0x1] silence_start: -2.5e-05\n"
        "[silencedetect @ 0x1] silence_end: 1.25e+01 | silence_duration: 12.5\n"
    )

    assert interpreta_silencios(saida, 20.0) == [(6.25e-05, 3.0), (0.0, 12.5)]


def test_r18_03_orfaos_aninhados_e_ass_sao_apagados(tmp_path: Path) -> None:
    pasta = tmp_path / "derivados"
    aninhada = pasta / "thumbnails-1"
    aninhada.mkdir(parents=True)
    orfaos = [
        aninhada / "quadro-1.0a1b2c3d.parcial.jpg",
        aninhada / "capa.ass",
        pasta / "item-1-legendado.ass",
    ]
    mantidos = [aninhada / "quadro-1.jpg", pasta / "item-1-legendado.mp4"]
    for arquivo in (*orfaos, *mantidos):
        arquivo.write_bytes(b"x")

    apagar_parciais_orfaos(pasta)

    assert [a for a in orfaos if a.exists()] == []
    assert all(a.exists() for a in mantidos)

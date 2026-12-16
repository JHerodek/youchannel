"""Thumbnails e capa (RF-20) com FFmpeg: 3 quadros e capa com o título sobreposto.

Vídeo sintético preto 1280×720 de 10 s. A capa precisa ter pixels brancos do título que o quadro
do meio não tem.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np
from sqlalchemy import Engine

from youchannel_engine.pipeline.edit.reframe import le_cabecalho
from youchannel_engine.pipeline.thumbnails.capa import (
    extrai_quadro,
    gera_capa,
    instantes_dos_quadros,
)

LARGURA, ALTURA = 1280, 720


def _video_preto(caminho: Path) -> Path:
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-i", f"color=c=black:s={LARGURA}x{ALTURA}:d=10:r=10",
            "-c:v", "mpeg4", "-pix_fmt", "yuv420p", str(caminho),
        ],
        check=True, timeout=120, capture_output=True,
    )  # fmt: skip
    return caminho


def _brancos(caminho: Path) -> int:
    quadro = np.asarray(_ler_rgb(caminho))
    return int(np.sum(np.all(quadro > 200, axis=-1)))


def _ler_rgb(caminho: Path) -> np.ndarray:
    info = le_cabecalho(caminho)
    saida = subprocess.run(
        [
            "ffmpeg", "-v", "error", "-i", str(caminho), "-frames:v", "1",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
        ],
        check=True, timeout=120, capture_output=True,
    )  # fmt: skip
    return np.frombuffer(saida.stdout, dtype=np.uint8).reshape(info.altura, info.largura, 3)


def test_rf20_tres_quadros_e_capa(tmp_path: Path) -> None:
    video = _video_preto(tmp_path / "bruto.mp4")
    pasta = tmp_path / "thumbs"
    pasta.mkdir()
    cabecalho = le_cabecalho(video)

    instantes = instantes_dos_quadros(cabecalho.duracao)
    quadros = []
    for indice, instante in enumerate(instantes):
        destino = pasta / f"quadro-{indice + 1}.jpg"
        extrai_quadro(video, instante, destino)
        quadros.append(destino)
    capa = pasta / "capa.jpg"
    gera_capa(quadros[1], "Título de teste da capa", capa)

    assert len(quadros) == 3 and all(q.exists() for q in quadros)
    assert instantes == [2.0, 5.0, 8.0]
    assert capa.exists()
    assert le_cabecalho(capa).largura == LARGURA and le_cabecalho(capa).altura == ALTURA
    assert _brancos(quadros[1]) == 0
    assert _brancos(capa) > 1000  # título sobreposto
    assert video.exists()  # RN-05


def _engine_com_item(tmp_path: Path, video: Path, ligado: bool) -> tuple[Engine, int]:
    from datetime import UTC, datetime

    from sqlalchemy.orm import Session

    from youchannel_engine.db.migrate import migrate_database
    from youchannel_engine.db.models import Item, ItemMetadata, Setting
    from youchannel_engine.db.session import create_sqlite_engine, database_path

    agora = datetime(2026, 12, 16, tzinfo=UTC)
    migrate_database(tmp_path / "dados")
    engine = create_sqlite_engine(database_path(tmp_path / "dados"))
    with Session(engine) as session:
        session.add(Setting(key="thumbnails_enabled", value="true" if ligado else "false"))
        item = Item(source_path=str(video), file_hash="h", state="transcrito", created_at=agora)
        session.add(item)
        session.flush()
        session.add(
            ItemMetadata(
                item_id=item.id, network="youtube", title="Título do YouTube",
                description="", hashtags=[], tags=[], adjusted=False, created_at=agora,
            )
        )  # fmt: skip
        session.commit()
        return engine, item.id


def test_rf20_handler_grava_quadros_e_capa_so_ligado(tmp_path: Path) -> None:
    from sqlalchemy import select
    from sqlalchemy.orm import Session

    from youchannel_engine.db.models import Derivative, Job
    from youchannel_engine.jobs.queue import JobQueue, JobState
    from youchannel_engine.jobs.worker import Worker
    from youchannel_engine.pipeline.thumbnails.handler import criar_handler_thumbnails

    video = _video_preto(tmp_path / "bruto.mp4")
    engine, item_id = _engine_com_item(tmp_path, video, ligado=True)
    fila = JobQueue(engine)
    job_id = fila.enqueue(item_id, "gerar_thumbnails")
    Worker(
        fila, {"gerar_thumbnails": criar_handler_thumbnails(engine, tmp_path / "d")}
    ).process_next()
    with Session(engine) as session:
        derivados = session.scalars(select(Derivative).where(Derivative.item_id == item_id)).all()
        kinds = sorted(d.kind for d in derivados)
    assert kinds == ["capa", "thumbnail", "thumbnail", "thumbnail"]
    with Session(engine) as session:
        job = session.get(Job, job_id)
        assert job is not None and job.state == JobState.CONCLUIDO

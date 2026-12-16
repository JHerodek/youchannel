"""Pipeline completo com vídeo sintético 16:9 e todas as etapas ligadas (F4-T07, RF-17 a RF-20).

Vídeo gerado pelo FFmpeg (testsrc + sine); transcrição, LLM e publicação são os falsos do modo de
teste. Nada chama a rede. Confere cada saída: o reenquadrado 9:16, as legendas, os quadros e a capa.
"""

from __future__ import annotations

import subprocess
from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from youchannel_engine import settings_store
from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import Derivative, Item, Job
from youchannel_engine.db.session import create_sqlite_engine, database_path
from youchannel_engine.jobs.queue import JobQueue
from youchannel_engine.jobs.worker import Worker
from youchannel_engine.main import handlers_do_pipeline
from youchannel_engine.pipeline.edit.etapas import derivado_final
from youchannel_engine.pipeline.edit.reframe import le_dimensoes

TOKEN = "token-de-teste-da-sessao"
ETAPAS_LIGADAS = (
    "silence_cut_enabled",
    "reframe_enabled",
    "captions_enabled",
    "thumbnails_enabled",
)


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    migrate_database(tmp_path / "dados")
    eng = create_sqlite_engine(database_path(tmp_path / "dados"))
    yield eng
    eng.dispose()


def _video_16_9(caminho: Path) -> Path:
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-i", "testsrc=size=320x180:rate=10:duration=4",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=4",
            "-shortest", "-c:v", "mpeg4", "-pix_fmt", "yuv420p", "-c:a", "aac", str(caminho),
        ],
        check=True, timeout=120, capture_output=True,
    )  # fmt: skip
    return caminho


def test_rf17_a_rf20_pipeline_completo(engine: Engine, tmp_path: Path) -> None:
    dados = tmp_path / "dados"
    configuracoes = Settings(port=8765, session_token=TOKEN, data_dir=dados, fake_pipeline=True)
    for chave in ETAPAS_LIGADAS:
        settings_store.gravar(engine, {chave: "true"})
    fila = JobQueue(engine)
    tipos = handlers_do_pipeline(configuracoes, engine, fila)
    video = _video_16_9(tmp_path / "bruto.mp4")

    fila.enqueue(None, "importar", {"paths": [str(video)]})
    worker = Worker(fila, tipos)
    while worker.process_next():
        pass

    with Session(engine) as session:
        jobs = [(j.kind, j.state) for j in session.scalars(select(Job).order_by(Job.id))]
        derivados = {(d.kind, d.path) for d in session.scalars(select(Derivative)).all()}
    # Todas as etapas rodaram, nessa ordem; os quadros vêm por último, depois dos metadados.
    assert [kind for kind, _ in jobs] == [
        "importar", "transcrever", "cortar_silencios", "reenquadrar",
        "legendar", "metadados", "gerar_thumbnails",
    ]  # fmt: skip
    assert {estado for _, estado in jobs} == {"concluido"}

    tipos_de_derivado = {kind for kind, _ in derivados}
    assert {"reenquadrado", "legendado", "thumbnail", "capa"} <= tipos_de_derivado
    assert sum(1 for kind, _ in derivados if kind == "thumbnail") == 3

    # O reenquadrado sai em 9:16 e o derivado final da publicação é a última etapa de edição.
    reenquadrado = next(path for kind, path in derivados if kind == "reenquadrado")
    assert le_dimensoes(Path(reenquadrado)) == (1080, 1920)
    final = derivado_final(engine, _item_id(engine))
    assert final is not None and final.kind == "legendado"
    assert Path(final.path).exists()


def _item_id(engine: Engine) -> int:
    with Session(engine) as session:
        return session.scalars(select(Item.id)).one()

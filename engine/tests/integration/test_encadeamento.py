"""Encadeamento importar → transcrever → metadados e modo de teste (F2-4-T03a, RF-02, RF-03, RF-04).

Vídeo sintético do FFmpeg em tmp_path; transcrição e LLM são os falsos do modo de teste.
Nada chama a rede nem o Whisper.
"""

from __future__ import annotations

import subprocess
from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import Item, ItemMetadata, Job, Transcript
from youchannel_engine.db.session import create_sqlite_engine, database_path
from youchannel_engine.jobs.queue import JobQueue, JobState
from youchannel_engine.jobs.worker import Handler, Worker
from youchannel_engine.main import handlers_do_pipeline
from youchannel_engine.pipeline.fakes import TEXTO_FALSO

TOKEN = "token-de-teste-da-sessao"


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    migrate_database(tmp_path / "dados")
    eng = create_sqlite_engine(database_path(tmp_path / "dados"))
    yield eng
    eng.dispose()


def _settings(tmp_path: Path, *, fake: bool) -> Settings:
    return Settings(port=8765, session_token=TOKEN, data_dir=tmp_path / "dados", fake_pipeline=fake)


def _video(caminho: Path) -> Path:
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-i", "testsrc=size=160x120:rate=10:duration=1",
            "-c:v", "mpeg4", "-pix_fmt", "yuv420p", str(caminho),
        ],
        check=True,
        timeout=120,
        capture_output=True,
    )  # fmt: skip
    return caminho


def _processa_tudo(fila: JobQueue, tipos: dict[str, Handler]) -> None:
    worker = Worker(fila, tipos)
    while worker.process_next():
        pass


def _kinds(engine: Engine) -> list[tuple[str, str]]:
    with Session(engine) as session:
        return [(j.kind, j.state) for j in session.scalars(select(Job).order_by(Job.id))]


def test_rf02_importar_encadeia_transcricao_e_metadados(engine: Engine, tmp_path: Path) -> None:
    fila = JobQueue(engine)
    tipos = handlers_do_pipeline(_settings(tmp_path, fake=True), engine, fila)
    video = _video(tmp_path / "aula.mp4")
    fila.enqueue(None, "importar", {"paths": [str(video)]})

    _processa_tudo(fila, tipos)

    # Um job de metadados para o item, que gera uma linha por rede de destino.
    assert _kinds(engine) == [
        ("importar", JobState.CONCLUIDO),
        ("transcrever", JobState.CONCLUIDO),
        ("cortar_silencios", JobState.CONCLUIDO),
        ("reenquadrar", JobState.CONCLUIDO),
        ("legendar", JobState.CONCLUIDO),
        ("metadados", JobState.CONCLUIDO),
        ("gerar_thumbnails", JobState.CONCLUIDO),
    ]
    with Session(engine) as session:
        item = session.scalars(select(Item)).one()
        transcricao = session.scalars(select(Transcript)).one()
        metadados = session.scalars(select(ItemMetadata)).all()
        assert transcricao.item_id == item.id
        assert transcricao.text == TEXTO_FALSO
        assert {m.network for m in metadados} == {"youtube", "instagram", "tiktok"}
        assert {m.title for m in metadados} == {"Título gerado de teste"}


def test_rf02_importacao_sem_item_novo_nao_encadeia(engine: Engine, tmp_path: Path) -> None:
    fila = JobQueue(engine)
    tipos = handlers_do_pipeline(_settings(tmp_path, fake=True), engine, fila)
    fila.enqueue(None, "importar", {"paths": [str(tmp_path / "nao-existe.mp4")]})

    _processa_tudo(fila, tipos)

    assert _kinds(engine) == [("importar", JobState.CONCLUIDO)]


def test_sem_modo_de_teste_a_cadeia_segue_ate_os_metadados(engine: Engine, tmp_path: Path) -> None:
    # F2-4-T04: a chave do LLM chega pelo main, então os metadados rodam fora do modo de teste.
    tipos = handlers_do_pipeline(_settings(tmp_path, fake=False), engine, JobQueue(engine))
    assert set(tipos) == {
        "importar",
        "transcrever",
        "cortar_silencios",
        "reenquadrar",
        "legendar",
        "gerar_thumbnails",
        "metadados",
        "baixar_modelo",
        "analisar_comentarios",
        "publicar",  # FC1-T01: publicação real também fora do modo de teste
        "coletar_metricas",  # FC1-T08: métricas, comentários e análise semanal em produção
        "coletar_comentarios",
        "analisar_comentarios_semanal",
    }


def test_modo_de_teste_registra_metadados(engine: Engine, tmp_path: Path) -> None:
    tipos = handlers_do_pipeline(_settings(tmp_path, fake=True), engine, JobQueue(engine))
    assert set(tipos) == {
        "importar",
        "transcrever",
        "cortar_silencios",
        "reenquadrar",
        "legendar",
        "gerar_thumbnails",
        "metadados",
        "baixar_modelo",
        "publicar",
        "coletar_metricas",
        "analisar_comentarios",
    }


@pytest.mark.parametrize(
    ("valor", "esperado"), [("1", True), ("0", False), ("", False), ("true", False)]
)
def test_variavel_do_modo_de_teste_so_vale_com_1(valor: str, esperado: bool) -> None:
    ambiente = {
        "YOUCHANNEL_PORT": "8765",
        "YOUCHANNEL_SESSION_TOKEN": TOKEN,
        "YOUCHANNEL_FAKE_PIPELINE": valor,
    }
    assert Settings.from_env(ambiente).fake_pipeline is esperado

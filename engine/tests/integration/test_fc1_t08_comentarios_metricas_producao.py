"""Comentários e métricas fora do modo de teste (FC1-T08, R1-L8): handlers registrados e rotinas
periódicas (coleta diária, análise semanal) enfileiradas pelo tique, sem duplicar (RF-26, RF-32,
RF-33, RN-20). Sem rede."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from youchannel_engine.comments.analysis.job import KIND_ANALISAR_COMENTARIOS
from youchannel_engine.comments.coleta import KIND_COLETAR_COMENTARIOS
from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import Job
from youchannel_engine.db.session import create_sqlite_engine, database_path
from youchannel_engine.jobs.metricas import KIND_COLETAR_METRICAS
from youchannel_engine.jobs.queue import JobQueue
from youchannel_engine.jobs.rotinas import (
    INTERVALO_DA_ANALISE,
    INTERVALO_DA_COLETA,
    KIND_ANALISAR_COMENTARIOS_SEMANAL,
    enfileira_rotinas,
)
from youchannel_engine.main import create_app, handlers_do_pipeline


def _settings(tmp_path: Path) -> Settings:
    dados = tmp_path / "dados"
    migrate_database(dados)
    return Settings(port=8765, session_token="t", data_dir=dados, fake_pipeline=False)


def test_fc1_t08_producao_registra_handlers_de_comentarios_e_metricas(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    engine = create_sqlite_engine(database_path(settings.data_dir))
    tipos = handlers_do_pipeline(settings, engine, JobQueue(engine))
    assert KIND_COLETAR_COMENTARIOS in tipos
    assert KIND_COLETAR_METRICAS in tipos
    assert KIND_ANALISAR_COMENTARIOS in tipos
    assert KIND_ANALISAR_COMENTARIOS_SEMANAL in tipos
    create_app(settings)  # a montagem completa também não falha


def _kinds(engine: Engine) -> list[str]:
    with Session(engine) as session:
        return list(session.scalars(select(Job.kind).order_by(Job.id)).all())


def test_fc1_t08_tique_enfileira_coleta_diaria_e_analise_semanal_sem_duplicar(
    tmp_path: Path,
) -> None:
    settings = _settings(tmp_path)
    engine = create_sqlite_engine(database_path(settings.data_dir))
    fila = JobQueue(engine)
    agora = datetime.now(UTC)
    enfileira_rotinas(engine, fila, agora)
    assert sorted(_kinds(engine)) == sorted(
        [KIND_COLETAR_COMENTARIOS, KIND_ANALISAR_COMENTARIOS_SEMANAL]
    )
    enfileira_rotinas(engine, fila, agora + timedelta(minutes=5))
    assert len(_kinds(engine)) == 2  # sem duplicar

    depois_da_coleta = agora + INTERVALO_DA_COLETA + timedelta(minutes=1)
    enfileira_rotinas(engine, fila, depois_da_coleta)
    assert _kinds(engine).count(KIND_COLETAR_COMENTARIOS) == 2
    assert _kinds(engine).count(KIND_ANALISAR_COMENTARIOS_SEMANAL) == 1

    enfileira_rotinas(engine, fila, agora + INTERVALO_DA_ANALISE + timedelta(minutes=1))
    assert _kinds(engine).count(KIND_ANALISAR_COMENTARIOS_SEMANAL) == 2

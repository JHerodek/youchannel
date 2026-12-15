"""Aplicação FastAPI do motor e ponto de entrada (`python -m youchannel_engine`)."""

from __future__ import annotations

from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from sqlalchemy import Engine

from youchannel_engine import __version__
from youchannel_engine.api.v1.router import api_router
from youchannel_engine.core.config import HOST, ConfigError, Settings
from youchannel_engine.core.errors import install_problem_handlers
from youchannel_engine.core.logging import configure_logging
from youchannel_engine.db.migrate import MigrationError, migrate_database
from youchannel_engine.db.session import create_sqlite_engine, database_path
from youchannel_engine.jobs.chain import depois_da_importacao, depois_da_transcricao
from youchannel_engine.jobs.queue import JobQueue
from youchannel_engine.jobs.worker import Handler, WorkerPool
from youchannel_engine.pipeline.fakes import LLMFalso, transcritor_falso
from youchannel_engine.pipeline.importer.handler import criar_handler_importar
from youchannel_engine.pipeline.metadata.handler import criar_handler_metadados
from youchannel_engine.pipeline.transcribe.handler import criar_handler_transcrever
from youchannel_engine.pipeline.transcribe.types import Transcriber
from youchannel_engine.pipeline.transcribe.whisper import MODELS_DIRNAME, make_whisper_transcriber

# Redes de destino dos metadados gerados após a transcrição. Só o YouTube existe na Fase 2.
REDES_DOS_METADADOS = ["youtube"]


def handlers_do_pipeline(settings: Settings, engine: Engine, fila: JobQueue) -> dict[str, Handler]:
    """Handlers padrão com o encadeamento importar → transcrever → metadados.

    O handler `metadados` só existe com o pipeline falso: a chave do LLM chega com F2-4-T04.
    Sem ele, a cadeia termina em `transcrever`.
    """
    transcritor: Transcriber
    if settings.fake_pipeline:
        transcritor = transcritor_falso
    else:
        transcritor = make_whisper_transcriber(settings.data_dir / MODELS_DIRNAME)
    transcrever = criar_handler_transcrever(engine, transcritor)
    tipos: dict[str, Handler] = {}
    if settings.fake_pipeline:
        tipos["metadados"] = criar_handler_metadados(engine, LLMFalso)
        transcrever = depois_da_transcricao(fila, transcrever, REDES_DOS_METADADOS)
    tipos["importar"] = depois_da_importacao(
        engine, fila, criar_handler_importar(engine, ffprobe=settings.ffprobe)
    )
    tipos["transcrever"] = transcrever
    return tipos


def create_app(settings: Settings, handlers: Mapping[str, Handler] | None = None) -> FastAPI:
    """`handlers` liga o tipo de job à função que o executa."""
    engine = create_sqlite_engine(database_path(settings.data_dir))
    fila = JobQueue(engine)
    tipos = handlers_do_pipeline(settings, engine, fila)
    tipos.update(handlers or {})

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # Ordem: primeiro devolve os jobs interrompidos à fila, só depois sobem os workers.
        fila: JobQueue = app.state.queue
        fila.recover_interrupted()
        pool = WorkerPool(fila, tipos)
        pool.start()
        try:
            yield
        finally:
            pool.stop()
            engine.dispose()

    # Sem /docs nem OpenAPI público: a documentação só é exposta com o cliente gerado (F2-1-T03).
    app = FastAPI(
        title="YouChannel Engine",
        version=__version__,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.engine = engine
    app.state.queue = fila
    install_problem_handlers(app)
    app.include_router(api_router)
    return app


def run() -> None:
    try:
        settings = Settings.from_env()
    except ConfigError as exc:
        raise SystemExit(f"youchannel-engine: {exc}") from exc
    configure_logging(settings.data_dir / "logs", [settings.session_token])
    try:
        migrate_database(settings.data_dir)
    except MigrationError as exc:
        raise SystemExit(f"youchannel-engine: {exc}") from exc
    uvicorn.run(create_app(settings), host=HOST, port=settings.port, log_level="warning")

"""Aplicação FastAPI do motor e ponto de entrada (`python -m youchannel_engine`)."""

from __future__ import annotations

import uvicorn
from fastapi import FastAPI

from youchannel_engine import __version__
from youchannel_engine.api.v1.router import api_router
from youchannel_engine.core.config import HOST, ConfigError, Settings
from youchannel_engine.core.errors import install_problem_handlers
from youchannel_engine.core.logging import configure_logging
from youchannel_engine.db.migrate import MigrationError, migrate_database


def create_app(settings: Settings) -> FastAPI:
    # Sem /docs nem OpenAPI público: a documentação só é exposta com o cliente gerado (F2-1-T03).
    app = FastAPI(
        title="YouChannel Engine",
        version=__version__,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.state.settings = settings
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

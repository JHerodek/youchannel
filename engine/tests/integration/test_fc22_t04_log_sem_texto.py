"""FC22-T04: falha de gravação não leva texto do usuário ao log nem a `Job.error`."""

from __future__ import annotations

import logging
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import Engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from youchannel_engine.core.logging import LOG_FILENAME, LOGGER_NAME, configure_logging
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import Job, Transcript
from youchannel_engine.db.session import create_sqlite_engine, database_path
from youchannel_engine.jobs.queue import JobQueue, JobState
from youchannel_engine.jobs.worker import JobContext, Worker

T0 = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)
PRIVADO = "FALA PRIVADA DO USUARIO"


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    migrate_database(tmp_path / "dados")
    eng = create_sqlite_engine(database_path(tmp_path / "dados"))
    yield eng
    eng.dispose()


@pytest.fixture
def motor_log(tmp_path: Path) -> Iterator[Path]:
    configure_logging(tmp_path / "logs")
    yield tmp_path / "logs" / LOG_FILENAME
    logger = logging.getLogger(LOGGER_NAME)
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()


def _job(engine: Engine, job_id: int) -> Job:
    with Session(engine) as session:
        job = session.get(Job, job_id)
        assert job is not None
        return job


def test_fc22_t04_engine_esconde_os_parametros(engine: Engine) -> None:
    assert engine.hide_parameters is True


def test_fc22_t04_falha_de_gravacao_nao_expoe_texto(engine: Engine, motor_log: Path) -> None:
    def grava_orfa(_ctx: JobContext) -> None:
        with Session(engine) as session:
            session.add(Transcript(item_id=999, language="pt", text=PRIVADO, segments=[]))
            session.commit()

    fila = JobQueue(engine)
    job_id = fila.enqueue(None, "transcrever", now=T0)

    assert Worker(fila, {"transcrever": grava_orfa}).process_next(T0)

    job = _job(engine, job_id)
    log = motor_log.read_text(encoding="utf-8")
    assert job.state == JobState.FALHOU
    assert "IntegrityError" in (job.error or "")
    assert "IntegrityError" in log
    assert "grava_orfa" in log  # o traceback continua apontando onde falhou
    assert PRIVADO not in log
    assert PRIVADO not in (job.error or "")


def test_fc22_t04_mensagem_do_driver_tambem_nao_aparece(engine: Engine, motor_log: Path) -> None:
    def falha(_ctx: JobContext) -> None:
        raise OperationalError("INSERT", {}, Exception(PRIVADO))

    fila = JobQueue(engine)
    job_id = fila.enqueue(None, "editar", now=T0)

    assert Worker(fila, {"editar": falha}).process_next(T0)

    assert PRIVADO not in motor_log.read_text(encoding="utf-8")
    assert PRIVADO not in (_job(engine, job_id).error or "")


def test_fc22_t04_falha_ao_gravar_o_estado_nao_expoe_texto(
    engine: Engine, motor_log: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def falha(*_args: object) -> None:
        raise OperationalError("UPDATE jobs", {}, Exception(PRIVADO))

    fila = JobQueue(engine)
    fila.enqueue(None, "editar", now=T0)
    monkeypatch.setattr(fila, "complete", falha)
    monkeypatch.setattr(fila, "release", falha)

    assert Worker(fila, {"editar": lambda _ctx: None}).process_next(T0)

    log = motor_log.read_text(encoding="utf-8")
    assert "OperationalError" in log
    assert PRIVADO not in log

"""R16-07: falha ao gravar o estado final não deixa o job preso em `em_execucao` (RNF-09)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import Job
from youchannel_engine.db.session import create_sqlite_engine, database_path
from youchannel_engine.jobs.errors import QuotaExceededError, TemporaryJobError
from youchannel_engine.jobs.queue import JobQueue, JobState
from youchannel_engine.jobs.worker import JobContext, Worker

T0 = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    migrate_database(tmp_path / "dados")
    eng = create_sqlite_engine(database_path(tmp_path / "dados"))
    yield eng
    eng.dispose()


def _estado(engine: Engine, job_id: int) -> str:
    with Session(engine) as session:
        job = session.get(Job, job_id)
        assert job is not None
        return job.state


def _travado() -> OperationalError:
    return OperationalError("UPDATE jobs", {}, Exception("database is locked"))


def _ok(_ctx: JobContext) -> None:
    return None


def _temporaria(_ctx: JobContext) -> None:
    raise TemporaryJobError("rede")


def _quota(_ctx: JobContext) -> None:
    raise QuotaExceededError("quota")


def _definitiva(_ctx: JobContext) -> None:
    raise ValueError("quebrou")


def _falha_n_vezes(
    monkeypatch: pytest.MonkeyPatch, fila: JobQueue, metodo: str, vezes: int
) -> list[int]:
    original = getattr(fila, metodo)
    chamadas: list[int] = []

    def falha(*args: Any, **kwargs: Any) -> Any:
        chamadas.append(1)
        if len(chamadas) <= vezes:
            raise _travado()
        return original(*args, **kwargs)

    monkeypatch.setattr(fila, metodo, falha)
    return chamadas


@pytest.mark.parametrize(
    ("handler", "metodo", "esperado"),
    [
        (_ok, "complete", JobState.CONCLUIDO),
        (_temporaria, "fail_temporary", JobState.NA_FILA),
        (_quota, "wait_quota", JobState.AGUARDANDO_QUOTA),
        (_definitiva, "fail_definitive", JobState.FALHOU),
    ],
)
def test_r16_07_falha_passageira_grava_o_estado_final(
    engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
    handler: Any,
    metodo: str,
    esperado: JobState,
) -> None:
    fila = JobQueue(engine)
    job_id = fila.enqueue(None, "editar", now=T0)
    _falha_n_vezes(monkeypatch, fila, metodo, 1)

    assert Worker(fila, {"editar": handler}).process_next(T0)

    assert _estado(engine, job_id) == esperado


def test_r16_07_falha_persistente_devolve_o_job_a_fila(
    engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    fila = JobQueue(engine)
    job_id = fila.enqueue(None, "editar", now=T0)
    chamadas = _falha_n_vezes(monkeypatch, fila, "complete", 99)

    assert Worker(fila, {"editar": _ok}).process_next(T0)

    assert len(chamadas) == 3
    assert _estado(engine, job_id) == JobState.NA_FILA
    # Volta com espera: não é repetido em laço enquanto o banco segue com problema.
    assert fila.claim_next(T0) is None


def test_r16_07_banco_fora_do_ar_libera_o_job_quando_voltar(
    engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    fila = JobQueue(engine)
    job_id = fila.enqueue(None, "editar", now=T0)
    _falha_n_vezes(monkeypatch, fila, "complete", 99)
    _falha_n_vezes(monkeypatch, fila, "release", 1)
    worker = Worker(fila, {"editar": _ok})

    assert worker.process_next(T0)
    assert _estado(engine, job_id) == JobState.EM_EXECUCAO

    worker.process_next(T0)
    assert _estado(engine, job_id) == JobState.NA_FILA

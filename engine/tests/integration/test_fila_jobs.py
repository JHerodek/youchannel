"""Fila de jobs e workers sobre o SQLite real (F2-1-T02, RF-02, RF-27, RN-06, RNF-09)."""

from __future__ import annotations

import random
import threading
import time
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import Item, Job
from youchannel_engine.db.session import create_sqlite_engine, database_path
from youchannel_engine.jobs.errors import (
    QuotaExceededError,
    TemporaryJobError,
    TransicaoInvalidaError,
)
from youchannel_engine.jobs.queue import JobQueue, JobState
from youchannel_engine.jobs.worker import JobContext, Worker, WorkerPool
from youchannel_engine.main import create_app

T0 = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)
MINUTO = timedelta(minutes=1)
TOKEN = "token-de-teste-da-sessao"


def _falha_temporaria(_ctx: JobContext) -> None:
    raise TemporaryJobError("rede indisponível")


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    migrate_database(tmp_path / "dados")
    eng = create_sqlite_engine(database_path(tmp_path / "dados"))
    yield eng
    eng.dispose()


def _item(engine: Engine) -> int:
    with Session(engine) as session:
        item = Item(source_path="a.mp4", file_hash="h", state="importado", created_at=T0)
        session.add(item)
        session.commit()
        return item.id


def _job(engine: Engine, job_id: int) -> tuple[str, int, datetime | None]:
    with Session(engine) as session:
        job = session.get(Job, job_id)
        assert job is not None
        return job.state, job.attempts, job.next_run_at


def test_rf02_fila_persiste(engine: Engine, tmp_path: Path) -> None:
    fila = JobQueue(engine)
    item = _item(engine)
    ids = [fila.enqueue(item, kind, now=T0) for kind in ("transcrever", "metadados", "cortar")]
    fila.claim_next(now=T0)  # um job fica em execução

    # "Fecha e reabre o app": novo engine sobre o mesmo arquivo.
    engine.dispose()
    reaberto = create_sqlite_engine(database_path(tmp_path / "dados"))
    try:
        estados = [_job(reaberto, job_id)[0] for job_id in ids]
    finally:
        reaberto.dispose()

    assert estados == [JobState.EM_EXECUCAO, JobState.NA_FILA, JobState.NA_FILA]


def test_rn06_backoff_5_tentativas(engine: Engine) -> None:
    fila = JobQueue(engine)
    job_id = fila.enqueue(_item(engine), "transcrever", now=T0)
    worker = Worker(fila, {"transcrever": _falha_temporaria}, rng=random.Random(0))

    agora = T0
    esperas: list[timedelta] = []
    for execucao in range(1, 7):
        assert worker.process_next(agora) is True
        estado, tentativas, proxima = _job(engine, job_id)
        assert tentativas == execucao
        if execucao < 6:
            assert estado == JobState.NA_FILA
            assert proxima is not None
            esperas.append(proxima - agora)
            # Antes da hora da retentativa, nada é reservado.
            assert worker.process_next(proxima - timedelta(seconds=1)) is False
            agora = proxima
        else:
            assert estado == JobState.FALHOU
            assert proxima is None

    # 1 execução inicial + 5 retentativas, com esperas de 1, 2, 4, 8 e 16 min (+ até 20%).
    bases = [1, 2, 4, 8, 16]
    assert len(esperas) == 5
    for espera, base in zip(esperas, bases, strict=True):
        assert timedelta(minutes=base) <= espera <= timedelta(minutes=base * 1.2)


def test_rn06_quota_nao_conta(engine: Engine) -> None:
    fila = JobQueue(engine)
    job_id = fila.enqueue(_item(engine), "publicar", now=T0)
    chamadas: list[int] = []

    def quota(ctx: JobContext) -> None:
        chamadas.append(ctx.attempts)
        if len(chamadas) == 1:
            raise QuotaExceededError("quota diária", retry_at=T0 + timedelta(hours=3))

    worker = Worker(fila, {"publicar": quota})
    assert worker.process_next(T0) is True

    estado, tentativas, proxima = _job(engine, job_id)
    assert estado == JobState.AGUARDANDO_QUOTA
    assert tentativas == 0
    assert proxima == T0 + timedelta(hours=3)
    # Antes da renovação, não é reservado; na hora, roda de novo sem ter contado tentativa.
    assert worker.process_next(T0 + timedelta(hours=2)) is False
    assert worker.process_next(T0 + timedelta(hours=3)) is True
    assert _job(engine, job_id)[0] == JobState.CONCLUIDO
    assert chamadas == [0, 0]


def test_rn06_quota_sem_hora_espera_1_h(engine: Engine) -> None:
    fila = JobQueue(engine)
    job_id = fila.enqueue(_item(engine), "publicar", now=T0)

    def quota(_ctx: JobContext) -> None:
        raise QuotaExceededError()

    Worker(fila, {"publicar": quota}).process_next(T0)

    assert _job(engine, job_id)[2] == T0 + timedelta(hours=1)


def test_rnf09_recupera_jobs(engine: Engine, tmp_path: Path) -> None:
    fila = JobQueue(engine)
    item = _item(engine)
    em_execucao = fila.enqueue(item, "transcrever", now=T0)
    aguardando = fila.enqueue(item, "publicar", now=T0)
    fila.claim_next(now=T0)  # o primeiro vai para em_execucao
    fila.wait_quota(aguardando, "quota", T0 + timedelta(hours=1), now=T0)

    # Queda abrupta do motor: nada foi concluído. Ao reabrir, o recovery roda antes dos workers.
    engine.dispose()
    reaberto = create_sqlite_engine(database_path(tmp_path / "dados"))
    try:
        recuperados = JobQueue(reaberto).recover_interrupted(now=T0 + MINUTO)
        assert recuperados == 1
        assert _job(reaberto, em_execucao)[0] == JobState.NA_FILA
        # Quem esperava quota continua esperando a quota: não foi interrompido.
        assert _job(reaberto, aguardando)[0] == JobState.AGUARDANDO_QUOTA
    finally:
        reaberto.dispose()


def test_rf02_progresso_e_conclusao_persistem(engine: Engine) -> None:
    fila = JobQueue(engine)
    job_id = fila.enqueue(_item(engine), "transcrever", now=T0)

    def progresso(ctx: JobContext) -> None:
        ctx.report_progress(40)
        assert _job(engine, ctx.job_id)[0] == JobState.EM_EXECUCAO

    Worker(fila, {"transcrever": progresso}).process_next(T0)

    estado, _, _ = _job(engine, job_id)
    assert estado == JobState.CONCLUIDO
    with Session(engine) as session:
        job = session.get(Job, job_id)
        assert job is not None
        assert job.progress == 100
        assert job.error is None


def test_rf02_progresso_fora_de_0_a_100_e_recusado(engine: Engine) -> None:
    fila = JobQueue(engine)
    job_id = fila.enqueue(_item(engine), "transcrever", now=T0)

    with pytest.raises(ValueError, match="fora de 0 a 100"):
        fila.mark_progress(job_id, 101)


def test_rf02_sem_handler_vira_falha_definitiva(engine: Engine) -> None:
    fila = JobQueue(engine)
    job_id = fila.enqueue(_item(engine), "inexistente", now=T0)

    Worker(fila, {}).process_next(T0)

    estado, tentativas, _ = _job(engine, job_id)
    assert estado == JobState.FALHOU
    assert tentativas == 0


def test_rf02_erro_inesperado_vira_falha_definitiva(engine: Engine) -> None:
    fila = JobQueue(engine)
    job_id = fila.enqueue(_item(engine), "transcrever", now=T0)

    def bug(_ctx: JobContext) -> None:
        raise KeyError("campo")

    Worker(fila, {"transcrever": bug}).process_next(T0)

    estado, _, _ = _job(engine, job_id)
    assert estado == JobState.FALHOU
    with Session(engine) as session:
        erro = session.scalars(select(Job.error).where(Job.id == job_id)).one()
    assert erro is not None
    assert "KeyError" in erro


def test_rf02_pool_processa_a_fila_e_para(engine: Engine) -> None:
    fila = JobQueue(engine)
    item = _item(engine)
    ids = [fila.enqueue(item, "transcrever", now=datetime.now(UTC)) for _ in range(5)]
    concluiu = threading.Event()
    lock = threading.Lock()
    contagem = {"n": 0}

    def handler(_ctx: JobContext) -> None:
        with lock:
            contagem["n"] += 1
            if contagem["n"] == len(ids):
                concluiu.set()

    pool = WorkerPool(fila, {"transcrever": handler}, workers=2, poll_interval=0.02)
    pool.start()
    try:
        assert concluiu.wait(timeout=10)
    finally:
        pool.stop()

    assert all(_job(engine, job_id)[0] == JobState.CONCLUIDO for job_id in ids)


def test_rf02_app_sobe_e_para_com_workers(tmp_path: Path) -> None:
    migrate_database(tmp_path / "dados")
    settings = Settings(port=8765, session_token=TOKEN, data_dir=tmp_path / "dados")
    chamados: list[str] = []

    def handler(ctx: JobContext) -> None:
        chamados.append(ctx.kind)

    with TestClient(create_app(settings, handlers={"ping": handler})) as client:
        resposta = client.get("/api/v1/health", headers={"Authorization": f"Bearer {TOKEN}"})
        assert resposta.status_code == 200

    assert chamados == []


def test_rf02_parar_pool_sem_iniciar_nao_trava(engine: Engine) -> None:
    # Parar um pool que nunca subiu deve voltar logo (não pode ficar esperando thread).
    pool = WorkerPool(JobQueue(engine), {}, workers=1, poll_interval=0.01)
    started = time.monotonic()
    pool.stop(timeout=0.5)
    assert time.monotonic() - started < 1.0


def test_rf02_pausar_e_retomar_job_na_fila(engine: Engine) -> None:
    fila = JobQueue(engine)
    job_id = fila.enqueue(None, "transcrever", now=T0)
    fila.pause(job_id, now=T0)
    assert _job(engine, job_id)[0] == JobState.PAUSADO
    # Job pausado não é reservado pelo worker.
    assert fila.claim_next(now=T0 + MINUTO) is None
    fila.resume(job_id, now=T0 + MINUTO)
    assert _job(engine, job_id) == (JobState.NA_FILA, 0, T0 + MINUTO)
    assert fila.claim_next(now=T0 + MINUTO) is not None


def test_rf02_nao_pausa_job_em_execucao(engine: Engine) -> None:
    fila = JobQueue(engine)
    job_id = fila.enqueue(None, "transcrever", now=T0)
    fila.claim_next(now=T0)
    with pytest.raises(TransicaoInvalidaError):
        fila.pause(job_id, now=T0)
    with pytest.raises(TransicaoInvalidaError):
        fila.cancel(job_id, now=T0)
    assert _job(engine, job_id)[0] == JobState.EM_EXECUCAO


def test_rf02_cancelar_tira_da_fila_e_repetir_zera_tentativas(engine: Engine) -> None:
    fila = JobQueue(engine)
    job_id = fila.enqueue(None, "transcrever", now=T0)
    fila.cancel(job_id, now=T0)
    assert _job(engine, job_id) == (JobState.CANCELADO, 0, None)
    assert fila.claim_next(now=T0 + MINUTO) is None
    fila.retry(job_id, now=T0 + MINUTO)
    assert _job(engine, job_id) == (JobState.NA_FILA, 0, T0 + MINUTO)


def test_rf02_repetir_so_vale_para_falho_ou_cancelado(engine: Engine) -> None:
    fila = JobQueue(engine)
    job_id = fila.enqueue(None, "transcrever", now=T0)
    with pytest.raises(TransicaoInvalidaError):
        fila.retry(job_id, now=T0)
    with pytest.raises(TransicaoInvalidaError):
        fila.resume(job_id, now=T0)


def test_rf02_acao_em_job_inexistente_levanta_lookup(engine: Engine) -> None:
    fila = JobQueue(engine)
    with pytest.raises(LookupError):
        fila.cancel(999, now=T0)

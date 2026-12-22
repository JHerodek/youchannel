"""R8-4: um lote importado não pode atrasar publicação no horário (RF-02, RN-07)."""

from __future__ import annotations

import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.session import create_sqlite_engine, database_path
from youchannel_engine.jobs.queue import JobQueue
from youchannel_engine.jobs.worker import JobContext, Worker, WorkerPool

T0 = datetime(2026, 12, 22, 17, 55, tzinfo=UTC)


def _fila(tmp_path: Path) -> JobQueue:
    migrate_database(tmp_path)
    return JobQueue(create_sqlite_engine(database_path(tmp_path)))


def _espera(condicao: threading.Event) -> bool:
    return condicao.wait(timeout=10)


def test_r8_4_publicacao_vencida_sai_antes_do_lote_mais_antigo(tmp_path: Path) -> None:
    fila = _fila(tmp_path)
    for _ in range(20):
        fila.enqueue(None, "transcrever", now=T0)
    fila.enqueue(None, "publicar", now=T0 + timedelta(minutes=5))
    executados: list[str] = []
    handlers = {
        "transcrever": lambda ctx: executados.append(ctx.kind),
        "publicar": lambda ctx: executados.append(ctx.kind),
    }

    Worker(fila, handlers).process_next(T0 + timedelta(minutes=5))

    assert executados == ["publicar"]


def test_r8_4_publicar_nao_espera_os_workers_ocupados_com_lote(tmp_path: Path) -> None:
    fila = _fila(tmp_path)
    liberar = threading.Event()
    dois_ocupados = threading.Event()
    publicou = threading.Event()
    trava = threading.Lock()
    ativos = 0
    pico = 0

    def transcrever(_ctx: JobContext) -> None:
        nonlocal ativos, pico
        with trava:
            ativos += 1
            pico = max(pico, ativos)
            if ativos == 2:
                dois_ocupados.set()
        liberar.wait(timeout=30)
        with trava:
            ativos -= 1

    def publicar(_ctx: JobContext) -> None:
        publicou.set()

    for _ in range(5):
        fila.enqueue(None, "transcrever")
    pool = WorkerPool(
        fila, {"transcrever": transcrever, "publicar": publicar}, workers=2, poll_interval=0.02
    )
    pool.start()
    try:
        assert _espera(dois_ocupados)
        fila.enqueue(None, "publicar")

        assert _espera(publicou), "publicar ficou preso atrás do lote"

        # A capacidade reservada não aumenta o processamento pesado simultâneo.
        time.sleep(0.2)
        assert pico == 2
    finally:
        liberar.set()
        pool.stop()

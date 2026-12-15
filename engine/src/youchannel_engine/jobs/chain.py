"""Encadeia as etapas do pipeline: importar → transcrever → metadados (RF-02, RF-03, RF-04).

Cada elo enfileira o próximo só depois que o handler anterior terminou sem erro; assim uma
retentativa não duplica jobs. O encadeamento mora aqui, e não nos handlers, para que eles
continuem testáveis sozinhos.
"""

from __future__ import annotations

from sqlalchemy import Engine
from sqlalchemy.orm import Session

from youchannel_engine.db.models import Job
from youchannel_engine.jobs.queue import JobQueue
from youchannel_engine.jobs.worker import Handler, JobContext

KIND_TRANSCREVER = "transcrever"
KIND_METADADOS = "metadados"


def depois_da_importacao(engine: Engine, fila: JobQueue, handler: Handler) -> Handler:
    """Enfileira `transcrever` para cada item que a importação criou."""

    def encadeado(ctx: JobContext) -> None:
        handler(ctx)
        with Session(engine) as session:
            job = session.get(Job, ctx.job_id)
            resultado = job.result if job is not None else None
        item_ids = resultado.get("item_ids", []) if resultado else []
        for item_id in item_ids:
            fila.enqueue(item_id, KIND_TRANSCREVER)

    return encadeado


def depois_da_transcricao(fila: JobQueue, handler: Handler, redes: list[str]) -> Handler:
    """Enfileira `metadados` para o item recém-transcrito."""

    def encadeado(ctx: JobContext) -> None:
        handler(ctx)
        if ctx.item_id is not None:
            fila.enqueue(ctx.item_id, KIND_METADADOS, {"networks": redes})

    return encadeado

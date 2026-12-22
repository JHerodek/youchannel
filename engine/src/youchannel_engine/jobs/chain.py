"""Encadeia as etapas do pipeline: importar → transcrever → cortar → reenquadrar → legendar
→ metadados → quadros (F4-T06).

Cada elo enfileira o próximo só depois que o handler anterior terminou sem erro; assim uma
retentativa não duplica jobs. O encadeamento mora aqui, e não nos handlers, para que eles
continuem testáveis sozinhos.
"""

from __future__ import annotations

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from youchannel_engine.db.models import Job
from youchannel_engine.jobs.errors import TemporaryJobError
from youchannel_engine.jobs.queue import JobQueue
from youchannel_engine.jobs.worker import Handler, JobContext

KIND_TRANSCREVER = "transcrever"
KIND_CORTAR_SILENCIOS = "cortar_silencios"
KIND_METADADOS = "metadados"
KIND_REENQUADRAR = "reenquadrar"
KIND_LEGENDAR = "legendar"
KIND_QUADROS = "gerar_thumbnails"


def arquivo_em_uso_e_temporario(handler: Handler) -> Handler:
    """No Windows, apagar ou trocar um vídeo aberto em outro programa levanta `PermissionError`:
    o job é tentado de novo em vez de falhar de vez (R18-02).
    """

    def protegido(ctx: JobContext) -> None:
        try:
            handler(ctx)
        except PermissionError as erro:
            raise TemporaryJobError(f"arquivo em uso ou sem permissão: {erro}") from erro

    return protegido


def depois_da_importacao(engine: Engine, fila: JobQueue, handler: Handler) -> Handler:
    """Enfileira `transcrever` para cada item que a importação criou e ainda não o tem."""

    def encadeado(ctx: JobContext) -> None:
        handler(ctx)
        with Session(engine) as session:
            job = session.get(Job, ctx.job_id)
            resultado = job.result if job is not None else None
            item_ids = resultado.get("item_ids", []) if resultado else []
            # Reexecução do job: quem já tem `transcrever` não ganha outro (R17-01).
            enfileirados = set(
                session.scalars(
                    select(Job.item_id).where(
                        Job.kind == KIND_TRANSCREVER, Job.item_id.in_(item_ids)
                    )
                )
            )
        for item_id in (i for i in item_ids if i not in enfileirados):
            fila.enqueue(item_id, KIND_TRANSCREVER)

    return encadeado


def depois_da_transcricao(fila: JobQueue, handler: Handler) -> Handler:
    """Enfileira `cortar_silencios` para o item recém-transcrito (RF-18)."""

    def encadeado(ctx: JobContext) -> None:
        handler(ctx)
        if ctx.item_id is not None:
            fila.enqueue(ctx.item_id, KIND_CORTAR_SILENCIOS)

    return encadeado


def depois_do_corte(fila: JobQueue, handler: Handler) -> Handler:
    """Enfileira `reenquadrar` depois do corte; a etapa roda mesmo desligada (passa direto)."""

    def encadeado(ctx: JobContext) -> None:
        handler(ctx)
        if ctx.item_id is not None:
            fila.enqueue(ctx.item_id, KIND_REENQUADRAR, ctx.payload)

    return encadeado


def depois_do_reenquadramento(fila: JobQueue, handler: Handler) -> Handler:
    """Enfileira `legendar` depois do reenquadramento (F4-T06)."""

    def encadeado(ctx: JobContext) -> None:
        handler(ctx)
        if ctx.item_id is not None:
            fila.enqueue(ctx.item_id, KIND_LEGENDAR, ctx.payload)

    return encadeado


def depois_da_legendagem(fila: JobQueue, handler: Handler, redes: list[str]) -> Handler:
    """Depois das legendas: `metadados` (com LLM), ou só os quadros numa troca de etapas.

    `so_edicao` no payload vem da Revisão (F4-T06): os metadados editados pelo usuário ficam
    como estão e o LLM não é chamado de novo.
    """

    def encadeado(ctx: JobContext) -> None:
        handler(ctx)
        if ctx.item_id is None:
            return
        if ctx.payload and ctx.payload.get("so_edicao"):
            fila.enqueue(ctx.item_id, KIND_QUADROS, ctx.payload)
        else:
            fila.enqueue(ctx.item_id, KIND_METADADOS, {"networks": redes})

    return encadeado

"""Rotas de jobs: estado e progresso (RF-02, RF-14)."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request
from sqlalchemy import func, select, update

from youchannel_engine.api.v1.deps import QueueDep, SessionDep
from youchannel_engine.api.v1.schemas import JobOut, ListaJobs
from youchannel_engine.db.models import Item, Job, Publication
from youchannel_engine.jobs.cleanup import (
    ITEM_ENCERRADOS,
    KINDS_DE_EDICAO,
    limpar_apos_edicao,
    limpar_se_concluido,
)
from youchannel_engine.jobs.errors import TransicaoInvalidaError
from youchannel_engine.scheduler.dispatch import KIND_PUBLICAR

_log = logging.getLogger(__name__)
# Publicações que dependem de um job `publicar` na fila para sair (RN-11).
_DEPENDEM_DO_JOB = ("enfileirada", "aguardando_quota")

router = APIRouter(prefix="/jobs", tags=["jobs"])
Limite = Annotated[int, Query(ge=1, le=200)]
Deslocamento = Annotated[int, Query(ge=0)]


@router.get("", response_model=ListaJobs)
def listar(
    session: SessionDep,
    item_id: int | None = None,
    limit: Limite = 50,
    offset: Deslocamento = 0,
) -> ListaJobs:
    filtro = [] if item_id is None else [Job.item_id == item_id]
    total = session.scalar(select(func.count()).select_from(Job).where(*filtro)) or 0
    linhas = session.scalars(
        select(Job).where(*filtro).order_by(Job.id).limit(limit).offset(offset)
    ).all()
    return ListaJobs(
        items=[JobOut.model_validate(linha) for linha in linhas],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{job_id}", response_model=JobOut)
def detalhar(job_id: int, session: SessionDep) -> JobOut:
    job = session.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return JobOut.model_validate(job)


def _acao(job_id: int, session: SessionDep, operacao: Callable[[int], None]) -> JobOut:
    """Executa uma ação da fila e devolve o job atualizado (RF-02)."""
    try:
        operacao(job_id)
    except LookupError as erro:
        raise HTTPException(status_code=404, detail="Job not found") from erro
    except TransicaoInvalidaError as erro:
        raise HTTPException(status_code=409, detail=str(erro)) from erro
    session.expire_all()
    job = session.get(Job, job_id)
    assert job is not None
    return JobOut.model_validate(job)


@router.post("/{job_id}/pausar", response_model=JobOut)
def pausar(job_id: int, session: SessionDep, fila: QueueDep) -> JobOut:
    return _acao(job_id, session, fila.pause)


@router.post("/{job_id}/retomar", response_model=JobOut)
def retomar(job_id: int, session: SessionDep, fila: QueueDep) -> JobOut:
    return _acao(job_id, session, fila.resume)


@router.post("/{job_id}/cancelar", response_model=JobOut)
def cancelar(job_id: int, session: SessionDep, fila: QueueDep, request: Request) -> JobOut:
    job = session.get(Job, job_id)
    saida = _acao(job_id, session, fila.cancel)
    if job is not None and job.kind == KIND_PUBLICAR:
        _cancela_publicacao_do_job(session, request, job)
    elif job is not None and job.kind in KINDS_DE_EDICAO and job.item_id is not None:
        # Era o que segurava a limpeza do item (R17-02).
        try:
            limpar_apos_edicao(request.app.state.engine, job.item_id)
        except Exception:
            _log.exception("limpeza do item %s falhou depois do cancelamento", job.item_id)
    return saida


def _cancela_publicacao_do_job(session: SessionDep, request: Request, job: Job) -> None:
    """R3-A2: sem o job, a publicação `enfileirada` ficaria presa; ela passa a `cancelado`."""
    publicacao_id = (job.payload or {}).get("publication_id")
    if publicacao_id is None:
        return
    resultado = session.execute(
        update(Publication)
        .where(Publication.id == int(publicacao_id), Publication.state.in_(_DEPENDEM_DO_JOB))
        .values(state="cancelado", updated_at=datetime.now(UTC))
    )
    session.commit()
    if getattr(resultado, "rowcount", 0) == 1 and job.item_id is not None:
        try:
            limpar_se_concluido(request.app.state.engine, job.item_id)
        except Exception:
            _log.exception("limpeza do item %s falhou depois do cancelamento", job.item_id)


@router.post("/{job_id}/repetir", response_model=JobOut)
def repetir(job_id: int, session: SessionDep, fila: QueueDep) -> JobOut:
    job = session.get(Job, job_id)
    if job is not None and job.kind in KINDS_DE_EDICAO and job.item_id is not None:
        estado = session.scalar(select(Item.state).where(Item.id == job.item_id))
        if estado in ITEM_ENCERRADOS:
            raise HTTPException(
                status_code=409, detail=f"item está em '{estado}'; a edição não é refeita"
            )
    return _acao(job_id, session, fila.retry)

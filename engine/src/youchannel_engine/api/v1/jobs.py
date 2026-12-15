"""Rotas de jobs: estado e progresso (RF-02, RF-14)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import func, select

from youchannel_engine.api.v1.deps import QueueDep, SessionDep
from youchannel_engine.api.v1.schemas import JobOut, ListaJobs
from youchannel_engine.db.models import Job
from youchannel_engine.jobs.errors import TransicaoInvalidaError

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
def cancelar(job_id: int, session: SessionDep, fila: QueueDep) -> JobOut:
    return _acao(job_id, session, fila.cancel)


@router.post("/{job_id}/repetir", response_model=JobOut)
def repetir(job_id: int, session: SessionDep, fila: QueueDep) -> JobOut:
    return _acao(job_id, session, fila.retry)

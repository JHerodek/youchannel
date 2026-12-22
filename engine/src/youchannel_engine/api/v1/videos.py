"""Rotas de vídeos: importar (202 + job_id), listar e detalhar (RF-01).

A rota só enfileira ou consulta; a varredura e o ffprobe rodam no worker (F2-2-T01).
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import FileResponse
from sqlalchemy import func, select

from youchannel_engine.api.v1.deps import QueueDep, SessionDep
from youchannel_engine.api.v1.schemas import ImportarRequest, ItemOut, JobAceito, ListaVideos
from youchannel_engine.db.models import Item
from youchannel_engine.pipeline.edit.etapas import video_final

router = APIRouter(prefix="/videos", tags=["videos"])

IMPORTAR_KIND = "importar"
Limite = Annotated[int, Query(ge=1, le=200)]
Deslocamento = Annotated[int, Query(ge=0)]


@router.post("", status_code=202, response_model=JobAceito)
def importar(corpo: ImportarRequest, fila: QueueDep) -> JobAceito:
    job_id = fila.enqueue(None, IMPORTAR_KIND, payload={"paths": corpo.paths})
    return JobAceito(job_id=job_id)


@router.get("", response_model=ListaVideos)
def listar(
    session: SessionDep,
    limit: Limite = 50,
    offset: Deslocamento = 0,
) -> ListaVideos:
    total = session.scalar(select(func.count()).select_from(Item)) or 0
    linhas = session.scalars(select(Item).order_by(Item.id).limit(limit).offset(offset)).all()
    return ListaVideos(
        items=[ItemOut.model_validate(linha) for linha in linhas],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{video_id}", response_model=ItemOut)
def detalhar(video_id: int, session: SessionDep) -> ItemOut:
    item = session.get(Item, video_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Video not found")
    return ItemOut.model_validate(item)


@router.get("/{video_id}/video", response_class=FileResponse)
def assistir(video_id: int, request: Request) -> FileResponse:
    """Vídeo que seria publicado, para o player da Revisão; o `FileResponse` atende `Range`."""
    try:
        caminho = video_final(request.app.state.engine, video_id)
    except LookupError as erro:
        raise HTTPException(status_code=404, detail="Video not found") from erro
    if not caminho.is_file():
        raise HTTPException(status_code=404, detail="Video file not found")
    # A edição refeita troca o arquivo sem mudar a URL: nada de cache.
    return FileResponse(caminho, headers={"Cache-Control": "no-store"})

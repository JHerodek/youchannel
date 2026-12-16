"""Rotas das miniaturas na tela Revisão: listar os quadros e a capa e escolher uma (RF-20).

A rota só lê e grava a marca de escolha; nada aqui envia imagem à rede (isso é F4-T05).
"""

from __future__ import annotations

from dataclasses import asdict

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from youchannel_engine.api.v1.deps import SessionDep
from youchannel_engine.pipeline.thumbnails.escolha import (
    Miniatura,
    escolhe_miniatura,
    lista_miniaturas,
)

router = APIRouter(prefix="/videos", tags=["miniaturas"])


class MiniaturaOut(BaseModel):
    id: int
    kind: str
    tempo_s: float | None
    escolhida: bool
    data_url: str


class MiniaturasOut(BaseModel):
    items: list[MiniaturaOut]


def _saida(lista: list[Miniatura]) -> MiniaturasOut:
    return MiniaturasOut(items=[MiniaturaOut(**asdict(miniatura)) for miniatura in lista])


@router.get("/{video_id}/miniaturas", response_model=MiniaturasOut)
def ler(video_id: int, session: SessionDep) -> MiniaturasOut:
    try:
        lista = lista_miniaturas(session, video_id)
    except LookupError as erro:
        raise HTTPException(status_code=404, detail=str(erro)) from erro
    return _saida(lista)


@router.put("/{video_id}/miniaturas/{derivado_id}/escolha", response_model=MiniaturasOut)
def escolher(video_id: int, derivado_id: int, session: SessionDep) -> MiniaturasOut:
    try:
        escolhe_miniatura(session, video_id, derivado_id)
        lista = lista_miniaturas(session, video_id)
    except LookupError as erro:
        raise HTTPException(status_code=404, detail=str(erro)) from erro
    return _saida(lista)

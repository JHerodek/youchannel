"""Rotas de sugestões de pico (RF-28): listar as pendentes, aceitar ou recusar.

A listagem recalcula as sugestões a partir da última coleta de métricas. Nenhuma rota
publica nada; aceitar só grava a hora na tabela de picos (RF-11).
"""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from youchannel_engine import settings_store
from youchannel_engine.scheduler import sugestoes

router = APIRouter(prefix="/sugestoes-pico", tags=["sugestoes-de-pico"])


class SugestaoOut(BaseModel):
    id: int
    dia: int
    hora: int
    media_slot: float
    media_canal: float
    amostras: int


class ListaSugestoesOut(BaseModel):
    itens: list[SugestaoOut]


def _saida(sugestao: sugestoes.SugestaoGravada) -> SugestaoOut:
    return SugestaoOut(
        id=sugestao.id,
        dia=sugestao.dia,
        hora=sugestao.hora,
        media_slot=sugestao.media_slot,
        media_canal=sugestao.media_canal,
        amostras=sugestao.amostras,
    )


@router.get("", response_model=ListaSugestoesOut)
def listar(request: Request) -> ListaSugestoesOut:
    engine = request.app.state.engine
    fuso = settings_store.valor(engine, "timezone") or "UTC"
    pendentes = sugestoes.atualizar_e_listar(engine, fuso, datetime.now(UTC))
    return ListaSugestoesOut(itens=[_saida(item) for item in pendentes])


def _decidir(request: Request, sugestao_id: int, aceitar: bool) -> SugestaoOut:
    try:
        decidida = sugestoes.decidir(
            request.app.state.engine, sugestao_id, aceitar, datetime.now(UTC)
        )
    except sugestoes.SugestaoNaoEncontrada as erro:
        raise HTTPException(status_code=404, detail="sugestão não encontrada") from erro
    except sugestoes.SugestaoJaDecidida as erro:
        raise HTTPException(status_code=409, detail="sugestão já foi decidida") from erro
    return _saida(decidida)


@router.post("/{sugestao_id}/aceitar", response_model=SugestaoOut)
def aceitar(request: Request, sugestao_id: int) -> SugestaoOut:
    return _decidir(request, sugestao_id, aceitar=True)


@router.post("/{sugestao_id}/recusar", response_model=SugestaoOut)
def recusar(request: Request, sugestao_id: int) -> SugestaoOut:
    return _decidir(request, sugestao_id, aceitar=False)

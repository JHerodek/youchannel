"""Rotas de horários de pico (RF-11): ler, editar, restaurar o padrão e a próxima sugestão.

As rotas só leem e gravam a tabela; nenhuma publica nada (RF-11 só sugere).
"""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select

from youchannel_engine import settings_store
from youchannel_engine.api.v1.deps import SessionDep
from youchannel_engine.db.models import Account
from youchannel_engine.pipeline.automatico import (
    ESTADO_CONTA_CONECTADA,
    proximo_pico_livre,
    regra_ativa,
)
from youchannel_engine.scheduler import peaks
from youchannel_engine.scheduler.crosspost import Regra

router = APIRouter(prefix="/peaks", tags=["horarios-de-pico"])


class JanelaModel(BaseModel):
    dia: int = Field(ge=0, le=6, description="0 = segunda, 6 = domingo")
    inicio: int = Field(ge=0, le=23)
    fim: int = Field(ge=1, le=24)


class TabelaIn(BaseModel):
    janelas: list[JanelaModel] = Field(max_length=168)


class FonteOut(BaseModel):
    titulo: str
    url: str
    periodo: str
    trecho: str


class RedeOut(BaseModel):
    rede: str
    janelas: list[JanelaModel]
    padrao: list[JanelaModel]
    fonte: FonteOut


class ListaRedesOut(BaseModel):
    redes: list[RedeOut]


class ProximoOut(BaseModel):
    rede: str
    fuso: str
    momento_utc: datetime | None


def _para_modelo(janelas: list[peaks.Janela]) -> list[JanelaModel]:
    return [JanelaModel(dia=j.dia, inicio=j.inicio, fim=j.fim) for j in janelas]


def _rede_out(request: Request, rede: str) -> RedeOut:
    engine = request.app.state.engine
    fonte = peaks.fonte_da_rede(rede)
    return RedeOut(
        rede=rede,
        janelas=_para_modelo(peaks.ler_janelas(engine, rede)),
        padrao=_para_modelo(list(peaks.PADROES[rede][1])),
        fonte=FonteOut(
            titulo=fonte.titulo, url=fonte.url, periodo=fonte.periodo, trecho=fonte.trecho
        ),
    )


def _rede_conhecida(rede: str) -> str:
    if rede not in peaks.PADROES:
        raise HTTPException(status_code=404, detail=f"a rede {rede!r} não tem tabela de pico")
    return rede


@router.get("", response_model=ListaRedesOut)
def listar(request: Request) -> ListaRedesOut:
    return ListaRedesOut(redes=[_rede_out(request, rede) for rede in peaks.REDES_COM_PICO])


@router.put("/{rede}", response_model=RedeOut)
def editar(rede: str, corpo: TabelaIn, request: Request) -> RedeOut:
    _rede_conhecida(rede)
    try:
        janelas = [peaks.Janela(dia=j.dia, inicio=j.inicio, fim=j.fim) for j in corpo.janelas]
        peaks.gravar_janelas(request.app.state.engine, rede, janelas)
    except ValueError as erro:
        raise HTTPException(status_code=422, detail=str(erro)) from erro
    return _rede_out(request, rede)


@router.post("/{rede}/restaurar", response_model=RedeOut)
def restaurar(rede: str, request: Request) -> RedeOut:
    _rede_conhecida(rede)
    peaks.restaurar_padrao(request.app.state.engine, rede)
    return _rede_out(request, rede)


@router.get("/{rede}/proximo", response_model=ProximoOut)
def proximo(rede: str, request: Request, session: SessionDep) -> ProximoOut:
    """Próximo pico da rede livre nas contas em que a Revisão agendaria (R12-8)."""
    _rede_conhecida(rede)
    engine = request.app.state.engine
    fuso = settings_store.valor(engine, "timezone")
    regra = regra_ativa(session)
    # A primeira rede da regra é a base da Revisão: as demais saem a partir do mesmo horário.
    if rede != regra.redes[0]:
        regra = Regra(nome=rede, redes=(rede,))
    contas = session.scalars(
        select(Account).where(
            Account.network.in_(regra.redes), Account.state == ESTADO_CONTA_CONECTADA
        )
    ).all()
    momento = proximo_pico_livre(
        engine, session, rede, regra, list(contas), datetime.now(UTC), fuso
    )
    return ProximoOut(rede=rede, fuso=fuso, momento_utc=momento)

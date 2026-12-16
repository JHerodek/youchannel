"""Rotas de publicações agendadas (RF-13): listar com filtros, reagendar e cancelar.

Só mexe em publicação que ainda não saiu: enfileirada, publicando ou publicada não muda
(RN-19 e RF-13). Datas chegam com fuso e são gravadas em UTC (RN-09).
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import AwareDatetime, BaseModel
from sqlalchemy import select

from youchannel_engine.api.v1.deps import SessionDep
from youchannel_engine.db.models import Publication

router = APIRouter(prefix="/publications", tags=["publicacoes"])

AGENDADO = "agendado"
ATRASADO = "atrasado"
AGUARDANDO_QUOTA = "aguardando_quota"
CANCELADO = "cancelado"
ESTADOS_REAGENDAVEIS = frozenset({AGENDADO, ATRASADO, AGUARDANDO_QUOTA})
ESTADOS_CANCELAVEIS = frozenset({AGENDADO, ATRASADO, AGUARDANDO_QUOTA})

NetworkFiltro = Literal["youtube", "instagram", "tiktok"]


class PublicacaoOut(BaseModel):
    id: int
    item_id: int
    account_id: int
    network: str
    state: str
    scheduled_for: datetime | None
    external_id: str | None
    url: str | None


class ListaPublicacoesOut(BaseModel):
    items: list[PublicacaoOut]
    total: int


class ReagendarIn(BaseModel):
    scheduled_for: AwareDatetime


def _saida(publicacao: Publication) -> PublicacaoOut:
    return PublicacaoOut(
        id=publicacao.id,
        item_id=publicacao.item_id,
        account_id=publicacao.account_id,
        network=publicacao.network,
        state=publicacao.state,
        scheduled_for=publicacao.scheduled_for,
        external_id=publicacao.external_id,
        url=publicacao.url,
    )


def _publicacao(session: SessionDep, publicacao_id: int) -> Publication:
    publicacao = session.get(Publication, publicacao_id)
    if publicacao is None:
        raise HTTPException(status_code=404, detail="publicação não encontrada")
    return publicacao


@router.get("", response_model=ListaPublicacoesOut)
def listar(
    session: SessionDep,
    network: NetworkFiltro | None = None,
    state: str | None = Query(default=None, max_length=32),
) -> ListaPublicacoesOut:
    consulta = select(Publication).order_by(Publication.scheduled_for, Publication.id)
    if network is not None:
        consulta = consulta.where(Publication.network == network)
    if state is not None:
        consulta = consulta.where(Publication.state == state)
    linhas = session.scalars(consulta).all()
    return ListaPublicacoesOut(items=[_saida(p) for p in linhas], total=len(linhas))


@router.post("/{publicacao_id}/reagendar", response_model=PublicacaoOut)
def reagendar(publicacao_id: int, corpo: ReagendarIn, session: SessionDep) -> PublicacaoOut:
    publicacao = _publicacao(session, publicacao_id)
    if publicacao.state not in ESTADOS_REAGENDAVEIS:
        raise HTTPException(
            status_code=409,
            detail=f"publicação em {publicacao.state} não pode ser reagendada",
        )
    publicacao.scheduled_for = corpo.scheduled_for.astimezone(UTC)
    publicacao.state = AGENDADO
    publicacao.updated_at = datetime.now(UTC)
    session.commit()
    return _saida(publicacao)


@router.post("/{publicacao_id}/cancelar", response_model=PublicacaoOut)
def cancelar(publicacao_id: int, session: SessionDep) -> PublicacaoOut:
    publicacao = _publicacao(session, publicacao_id)
    if publicacao.state not in ESTADOS_CANCELAVEIS:
        raise HTTPException(
            status_code=409,
            detail=f"publicação em {publicacao.state} não pode ser cancelada",
        )
    publicacao.state = CANCELADO
    publicacao.updated_at = datetime.now(UTC)
    session.commit()
    return _saida(publicacao)

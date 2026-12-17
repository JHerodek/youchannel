"""Rotas do Google Agenda (RF-31, F6-1-T05a): estado e criação da agenda "YouChannel".

A agenda é criada uma vez; chamar de novo devolve a mesma (idempotente). O token vem na
chamada e não é gravado (RN-08).
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from youchannel_engine.api.v1.deps import SessionDep
from youchannel_engine.db.models import Setting
from youchannel_engine.publishers.google_calendar import NOME_DA_AGENDA, ErroDaAgenda

router = APIRouter(prefix="/calendario", tags=["calendário"])

CHAVE_DA_AGENDA = "google_calendar_id"


class AgendaOut(BaseModel):
    connected: bool
    calendar_id: str | None
    name: str = NOME_DA_AGENDA


class AgendaIn(BaseModel):
    access_token: str = Field(min_length=1, max_length=4096)


def _saida(session: Session) -> AgendaOut:
    registro = session.get(Setting, CHAVE_DA_AGENDA)
    if registro is None:
        return AgendaOut(connected=False, calendar_id=None)
    return AgendaOut(connected=True, calendar_id=registro.value)


@router.get("", response_model=AgendaOut)
def ler_agenda(session: SessionDep) -> AgendaOut:
    return _saida(session)


@router.post("/agenda", response_model=AgendaOut, status_code=201)
def criar_agenda(corpo: AgendaIn, request: Request, session: SessionDep) -> AgendaOut:
    if session.get(Setting, CHAVE_DA_AGENDA) is not None:
        return _saida(session)
    try:
        calendario_id: str = request.app.state.criar_agenda(corpo.access_token)
    except ErroDaAgenda as erro:
        raise HTTPException(status_code=502, detail=str(erro)) from None
    session.add(Setting(key=CHAVE_DA_AGENDA, value=calendario_id))
    session.commit()
    return _saida(session)

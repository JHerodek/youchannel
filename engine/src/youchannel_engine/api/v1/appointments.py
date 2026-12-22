"""Rotas de compromissos (RF-30): criar, listar por período e tipo, editar, cancelar e lembretes.

As datas chegam com fuso e são gravadas em UTC (RN-09). Nada aqui fala com a rede; o app
mostra a notificação do lembrete (F6-1-T04).
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select

from youchannel_engine.api.v1.deps import SessionDep
from youchannel_engine.db.models import Appointment
from youchannel_engine.scheduler import lembretes

router = APIRouter(prefix="/appointments", tags=["compromissos"])

TIPOS = Literal["gravacao", "reuniao", "parceria", "prazo", "outro"]


class CompromissoIn(BaseModel):
    kind: TIPOS
    title: str = Field(min_length=1, max_length=200)
    all_day: bool = False
    starts_at: datetime
    ends_at: datetime
    location: str | None = Field(default=None, max_length=500)
    link: str | None = None
    notes: str | None = None
    reminder_minutes: int | None = Field(default=None, ge=0, le=7 * 24 * 60)

    @model_validator(mode="after")
    def _datas_com_fuso_e_em_ordem(self) -> CompromissoIn:
        if self.starts_at.tzinfo is None or self.ends_at.tzinfo is None:
            raise ValueError("as datas precisam de fuso")
        if self.ends_at <= self.starts_at:
            raise ValueError("o fim precisa ser depois do início")
        return self


class CompromissoOut(BaseModel):
    id: int
    kind: str
    title: str
    all_day: bool
    starts_at: datetime
    ends_at: datetime
    location: str | None
    link: str | None
    notes: str | None
    reminder_minutes: int | None
    state: str


class ListaCompromissosOut(BaseModel):
    items: list[CompromissoOut]


class LembreteOut(BaseModel):
    id: int
    kind: str
    title: str
    starts_at: datetime
    ends_at: datetime


class ListaLembretesOut(BaseModel):
    items: list[LembreteOut]


def _saida(c: Appointment) -> CompromissoOut:
    return CompromissoOut(
        id=c.id,
        kind=c.kind,
        title=c.title,
        all_day=c.all_day,
        starts_at=c.starts_at,
        ends_at=c.ends_at,
        location=c.location,
        link=c.link,
        notes=c.notes,
        reminder_minutes=c.reminder_minutes,
        state=c.state,
    )


def _aplica(c: Appointment, corpo: CompromissoIn) -> None:
    # Só remarcar ou mudar a antecedência re-arma o lembrete; editar o resto não repete o aviso.
    if c.starts_at != corpo.starts_at or c.reminder_minutes != corpo.reminder_minutes:
        c.reminder_fired_at = None
    c.kind = corpo.kind
    c.title = corpo.title
    c.all_day = corpo.all_day
    c.starts_at = corpo.starts_at.astimezone(UTC)
    c.ends_at = corpo.ends_at.astimezone(UTC)
    c.location = corpo.location
    c.link = corpo.link
    c.notes = corpo.notes
    c.reminder_minutes = corpo.reminder_minutes
    c.updated_at = datetime.now(UTC)


@router.post("", status_code=201, response_model=CompromissoOut)
def criar(corpo: CompromissoIn, session: SessionDep) -> CompromissoOut:
    agora = datetime.now(UTC)
    compromisso = Appointment(state="ativo", created_at=agora, updated_at=agora)
    _aplica(compromisso, corpo)
    session.add(compromisso)
    session.commit()
    return _saida(compromisso)


@router.get("", response_model=ListaCompromissosOut)
def listar(
    session: SessionDep,
    inicio: datetime | None = None,
    fim: datetime | None = None,
    kind: TIPOS | None = None,
) -> ListaCompromissosOut:
    """Compromissos ativos que tocam o período [inicio, fim), opcionalmente de um tipo."""
    consulta = select(Appointment).where(Appointment.state == "ativo")
    if inicio is not None:
        consulta = consulta.where(Appointment.ends_at > inicio.astimezone(UTC))
    if fim is not None:
        consulta = consulta.where(Appointment.starts_at < fim.astimezone(UTC))
    if kind is not None:
        consulta = consulta.where(Appointment.kind == kind)
    linhas = session.scalars(consulta.order_by(Appointment.starts_at, Appointment.id)).all()
    return ListaCompromissosOut(items=[_saida(c) for c in linhas])


def _busca(session: SessionDep, compromisso_id: int) -> Appointment:
    compromisso = session.get(Appointment, compromisso_id)
    if compromisso is None:
        raise HTTPException(status_code=404, detail="compromisso não encontrado")
    return compromisso


@router.put("/{compromisso_id}", response_model=CompromissoOut)
def editar(compromisso_id: int, corpo: CompromissoIn, session: SessionDep) -> CompromissoOut:
    compromisso = _busca(session, compromisso_id)
    if compromisso.state != "ativo":
        raise HTTPException(status_code=409, detail="compromisso cancelado não se edita")
    _aplica(compromisso, corpo)
    session.commit()
    return _saida(compromisso)


@router.post("/{compromisso_id}/cancelar", response_model=CompromissoOut)
def cancelar(compromisso_id: int, session: SessionDep) -> CompromissoOut:
    compromisso = _busca(session, compromisso_id)
    compromisso.state = "cancelado"
    compromisso.updated_at = datetime.now(UTC)
    session.commit()
    return _saida(compromisso)


@router.get("/lembretes/vencidos", response_model=ListaLembretesOut)
def lembretes_vencidos(request: Request) -> ListaLembretesOut:
    """Lembretes que venceram agora. Cada um é devolvido uma única vez (o motor marca o disparo)."""
    vencidos = lembretes.lembretes_vencidos(request.app.state.engine, datetime.now(UTC))
    return ListaLembretesOut(
        items=[
            LembreteOut(
                id=v.id,
                kind=v.kind,
                title=v.title,
                starts_at=v.starts_at,
                ends_at=v.ends_at,
            )
            for v in vencidos
        ]
    )

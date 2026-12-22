"""Rotas do Google Agenda (RF-31, F6-1-T05a): estado e criação da agenda "YouChannel".

A agenda é criada uma vez; chamar de novo devolve a mesma (idempotente). Se ela foi apagada no
Google, o estado vira `connected: false` com o `calendar_id` antigo, e só um novo pedido do
usuário cria outra (R10-6). Com o token revogado, o app marca `requires_action` até reconectar
(R14-03, FL-04). O token vem na chamada e não é gravado (RN-08).
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import delete
from sqlalchemy.orm import Session

from youchannel_engine.api.v1.deps import SessionDep
from youchannel_engine.db.models import CalendarLink, Setting
from youchannel_engine.publishers.google_calendar import (
    NOME_DA_AGENDA,
    ErroDaAgenda,
    ErroHttpDaAgenda,
)
from youchannel_engine.scheduler.calendar_sync.sync import (
    CHAVE_DA_SINCRONIZACAO,
    CHAVE_EVENTOS_APAGADOS,
    CHAVE_RECORRENTES,
    CHAVE_SYNC_TOKEN,
    MODO_TUDO,
    eventos_recorrentes,
    sincronizar,
)

router = APIRouter(prefix="/calendario", tags=["calendário"])

CHAVE_DA_AGENDA = "google_calendar_id"
CHAVE_DA_AUSENCIA = "google_calendar_missing"
CHAVE_DE_REQUER_ACAO = "google_calendar_requires_action"
CHAVE_DO_ULTIMO_CICLO = "google_calendar_last_sync"
MODOS_DE_SINCRONIZACAO = Literal["tudo", "compromissos", "publicacoes"]


class AgendaOut(BaseModel):
    connected: bool
    calendar_id: str | None
    name: str = NOME_DA_AGENDA
    sync: MODOS_DE_SINCRONIZACAO = "tudo"
    # Só vai na resposta quando verdadeiro: o app precisa que o usuário reconecte.
    requires_action: bool = Field(default=False, exclude_if=lambda valor: not valor)
    # Último ciclo que terminou sem falha (UTC, ISO 8601); ausente se nunca houve.
    last_sync_at: str | None = Field(default=None, exclude_if=lambda valor: valor is None)
    # Títulos dos eventos recorrentes do Google, dos quais só a primeira ocorrência entra.
    recurring: list[str] = Field(default_factory=list, exclude_if=lambda valor: not valor)


class SincronizacaoIn(BaseModel):
    mode: MODOS_DE_SINCRONIZACAO


class AgendaIn(BaseModel):
    access_token: str = Field(min_length=1, max_length=4096)


class SincronizacaoAgendaOut(BaseModel):
    enviados: int
    recebidos: int
    perguntas: list[str]
    avisos: list[str]
    agenda_ausente: bool
    falha: str | None


def _saida(session: Session) -> AgendaOut:
    registro = session.get(Setting, CHAVE_DA_AGENDA)
    modo = session.get(Setting, CHAVE_DA_SINCRONIZACAO)
    sync = modo.value if modo is not None else "tudo"
    if registro is None:
        return AgendaOut(connected=False, calendar_id=None, sync=sync)  # type: ignore[arg-type]
    conectada = session.get(Setting, CHAVE_DA_AUSENCIA) is None
    ultimo = session.get(Setting, CHAVE_DO_ULTIMO_CICLO)
    return AgendaOut(
        connected=conectada,
        calendar_id=registro.value,
        sync=sync,  # type: ignore[arg-type]
        requires_action=session.get(Setting, CHAVE_DE_REQUER_ACAO) is not None,
        last_sync_at=ultimo.value if ultimo is not None else None,
        recurring=sorted(eventos_recorrentes(session).values()),
    )


def _marcar(session: Session, chave: str, ligado: bool) -> None:
    registro = session.get(Setting, chave)
    if ligado and registro is None:
        session.add(Setting(key=chave, value="1"))
    elif not ligado and registro is not None:
        session.delete(registro)
    session.commit()


def _agenda_sumiu(request: Request, token: str, calendario_id: str) -> bool:
    """Confere de novo antes de recriar, para não duplicar uma agenda que voltou a responder."""
    try:
        request.app.state.cliente_da_agenda(token, calendario_id).listar(None)
    except ErroHttpDaAgenda as erro:
        if erro.status == 404:
            return True
        raise
    return False


@router.get("", response_model=AgendaOut)
def ler_agenda(session: SessionDep) -> AgendaOut:
    return _saida(session)


@router.post("/agenda", response_model=AgendaOut, status_code=201)
def criar_agenda(corpo: AgendaIn, request: Request, session: SessionDep) -> AgendaOut:
    registro = session.get(Setting, CHAVE_DA_AGENDA)
    if registro is not None and session.get(Setting, CHAVE_DA_AUSENCIA) is None:
        _marcar(session, CHAVE_DE_REQUER_ACAO, False)
        return _saida(session)
    try:
        if registro is not None and not _agenda_sumiu(request, corpo.access_token, registro.value):
            _marcar(session, CHAVE_DA_AUSENCIA, False)
            _marcar(session, CHAVE_DE_REQUER_ACAO, False)
            return _saida(session)
        calendario_id: str = request.app.state.criar_agenda(corpo.access_token)
    except ErroDaAgenda as erro:
        raise HTTPException(status_code=502, detail=str(erro)) from None
    if registro is None:
        session.add(Setting(key=CHAVE_DA_AGENDA, value=calendario_id))
    else:
        # O syncToken, os vínculos e as exclusões tratadas são da agenda apagada: sem eles, tudo
        # é enviado à nova.
        registro.value = calendario_id
        chaves = (
            CHAVE_SYNC_TOKEN,
            CHAVE_EVENTOS_APAGADOS,
            CHAVE_RECORRENTES,
            CHAVE_DO_ULTIMO_CICLO,
        )
        session.execute(delete(Setting).where(Setting.key.in_(chaves)))
        session.execute(delete(CalendarLink))
    _marcar(session, CHAVE_DA_AUSENCIA, False)
    _marcar(session, CHAVE_DE_REQUER_ACAO, False)
    return _saida(session)


@router.post("/requer-acao", response_model=AgendaOut)
def marcar_requer_acao(session: SessionDep) -> AgendaOut:
    """O app perdeu o token do Google (revogado ou expirado): pede reconexão (R14-03, FL-04)."""
    if session.get(Setting, CHAVE_DA_AGENDA) is not None:
        _marcar(session, CHAVE_DE_REQUER_ACAO, True)
    return _saida(session)


@router.put("/sincronizacao", response_model=AgendaOut)
def definir_sincronizacao(corpo: SincronizacaoIn, session: SessionDep) -> AgendaOut:
    """Escolhe o que sincronizar (RF-31). Vale para as próximas sincronizações."""
    registro = session.get(Setting, CHAVE_DA_SINCRONIZACAO)
    anterior = registro.value if registro is not None else MODO_TUDO
    if corpo.mode != anterior:
        # O syncToken já passou pelos eventos fora do modo antigo: só uma listagem completa
        # os traz de volta.
        token = session.get(Setting, CHAVE_SYNC_TOKEN)
        if token is not None:
            session.delete(token)
    if registro is None:
        session.add(Setting(key=CHAVE_DA_SINCRONIZACAO, value=corpo.mode))
    else:
        registro.value = corpo.mode
    session.commit()
    return _saida(session)


@router.post("/sincronizar", response_model=SincronizacaoAgendaOut)
def sincronizar_agenda(
    corpo: AgendaIn, request: Request, session: SessionDep
) -> SincronizacaoAgendaOut:
    """Um ciclo de sincronização bidirecional (RF-31, RN-19). O app dispara a cada 5 minutos.

    O token vem na chamada e não é gravado (RN-08). Agenda apagada no Google devolve
    `agenda_ausente`: o app pergunta antes de recriar (decisão de F6-1-T06). Envio que falha
    num ciclo com perguntas ou avisos responde 200 com eles e com `falha` (R12-27).
    """
    registro = session.get(Setting, CHAVE_DA_AGENDA)
    if registro is None:
        raise HTTPException(status_code=409, detail="A agenda ainda não foi criada.")
    modo = session.get(Setting, CHAVE_DA_SINCRONIZACAO)
    escolhido = modo.value if modo is not None else MODO_TUDO
    remoto = request.app.state.cliente_da_agenda(corpo.access_token, registro.value)
    try:
        resultado = sincronizar(session, remoto, datetime.now(UTC), escolhido)
    except ErroDaAgenda as erro:
        session.rollback()
        raise HTTPException(status_code=502, detail=str(erro)) from None
    _marcar(session, CHAVE_DA_AUSENCIA, resultado.agenda_ausente)
    _marcar(session, CHAVE_DE_REQUER_ACAO, False)
    if not resultado.agenda_ausente and resultado.falha is None:
        session.merge(Setting(key=CHAVE_DO_ULTIMO_CICLO, value=datetime.now(UTC).isoformat()))
        session.commit()
    return SincronizacaoAgendaOut(
        enviados=resultado.enviados,
        recebidos=resultado.recebidos,
        perguntas=resultado.perguntas,
        avisos=resultado.avisos,
        agenda_ausente=resultado.agenda_ausente,
        falha=resultado.falha,
    )

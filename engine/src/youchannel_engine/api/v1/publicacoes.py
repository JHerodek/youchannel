"""Rotas de publicações agendadas (RF-13): listar com filtros, reagendar e cancelar.

Só mexe em publicação que ainda não saiu: enfileirada, publicando ou publicada não muda
(RN-19 e RF-13). `falhou` não é final: pode ser reagendada ou cancelada (R2-A3).
Datas chegam com fuso e são gravadas em UTC (RN-09).
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from pathlib import PureWindowsPath
from typing import Any, Literal, cast

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import AwareDatetime, BaseModel
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from youchannel_engine import settings_store
from youchannel_engine.api.v1.deps import SessionDep
from youchannel_engine.db.models import Account, Item, Job, Publication, PublicationAttempt
from youchannel_engine.jobs.cleanup import limpar_se_concluido
from youchannel_engine.pipeline.automatico import proximo_pico_livre, trava_de_agendamento
from youchannel_engine.publishers.base import Privacidade
from youchannel_engine.review import HORARIO_JA_PASSOU
from youchannel_engine.scheduler.crosspost import Regra
from youchannel_engine.scheduler.dispatch import (
    KIND_PUBLICAR,
    JobEmExecucaoError,
    cancela_jobs_pendentes,
    valores_da_sessao_ao_reagendar,
)

_log = logging.getLogger(__name__)

router = APIRouter(prefix="/publications", tags=["publicacoes"])

AGENDADO = "agendado"
ATRASADO = "atrasado"
AGUARDANDO_QUOTA = "aguardando_quota"
FALHOU = "falhou"
REQUER_ACAO = "requer_acao"
CANCELADO = "cancelado"
PUBLICADO = "publicado"
ESTADOS_REAGENDAVEIS = frozenset({AGENDADO, ATRASADO, AGUARDANDO_QUOTA, FALHOU, REQUER_ACAO})
ESTADOS_CANCELAVEIS = frozenset({AGENDADO, ATRASADO, AGUARDANDO_QUOTA, FALHOU, REQUER_ACAO})

NetworkFiltro = Literal["youtube", "instagram", "tiktok"]


class PublicacaoOut(BaseModel):
    id: int
    item_id: int
    item_name: str
    account_id: int
    account_name: str
    network: str
    state: str
    scheduled_for: datetime | None
    external_id: str | None
    url: str | None
    # R10-16: horário antigo com que o YouTube ficou; o usuário ajusta no Studio.
    stale_publish_at: datetime | None
    # R12-4: visibilidade antiga com que o YouTube ficou; o usuário ajusta no Studio.
    stale_visibility: Privacidade | None
    stale_text: bool


class TentativaOut(BaseModel):
    started_at: datetime
    finished_at: datetime | None
    result: str
    error_code: str | None
    error_message: str | None


class JobDaPublicacaoOut(BaseModel):
    id: int
    state: str
    attempts: int
    error: str | None


class DetalhePublicacaoOut(PublicacaoOut):
    attempts: list[TentativaOut]
    jobs: list[JobDaPublicacaoOut]


class ListaPublicacoesOut(BaseModel):
    items: list[PublicacaoOut]
    total: int


class ReagendarIn(BaseModel):
    scheduled_for: AwareDatetime


def _agora() -> datetime:
    """Relógio da recusa de horário passado; os testes com datas fixas o substituem."""
    return datetime.now(UTC)


def _horario_antigo(publicacao: Publication) -> datetime | None:
    """R10-16: o vídeo enviado veio de uma sessão aberta para outro horário.

    Uma sessão nova sempre grava o horário atual, e publicação enviada não se reagenda.
    """
    antigo = publicacao.upload_public_at
    if publicacao.state != PUBLICADO or antigo == publicacao.scheduled_for:
        return None
    return antigo


def _saida(session: Session, publicacao: Publication) -> PublicacaoOut:
    conta = session.get(Account, publicacao.account_id)
    item = session.get(Item, publicacao.item_id)
    return PublicacaoOut(
        id=publicacao.id,
        item_id=publicacao.item_id,
        # Caminho de origem do Windows; PureWindowsPath aceita também "/" no mesmo formato.
        item_name=PureWindowsPath(item.source_path).name if item is not None else "",
        account_id=publicacao.account_id,
        account_name=conta.display_name if conta is not None else "",
        network=publicacao.network,
        state=publicacao.state,
        scheduled_for=publicacao.scheduled_for,
        external_id=publicacao.external_id,
        url=publicacao.url,
        stale_publish_at=_horario_antigo(publicacao),
        stale_visibility=cast(Privacidade | None, publicacao.stale_visibility),
        stale_text=bool(publicacao.stale_text),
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
    return ListaPublicacoesOut(items=[_saida(session, p) for p in linhas], total=len(linhas))


@router.get("/{publicacao_id}", response_model=DetalhePublicacaoOut)
def detalhe(publicacao_id: int, session: SessionDep) -> DetalhePublicacaoOut:
    """RF-14: a publicação com o histórico de tentativas e os jobs de envio dela."""
    publicacao = _publicacao(session, publicacao_id)
    base = _saida(session, publicacao)
    tentativas = session.scalars(
        select(PublicationAttempt)
        .where(PublicationAttempt.publication_id == publicacao_id)
        .order_by(PublicationAttempt.id)
    ).all()
    jobs = [
        job
        for job in session.scalars(select(Job).where(Job.kind == KIND_PUBLICAR)).all()
        if job.payload and job.payload.get("publication_id") == publicacao_id
    ]
    return DetalhePublicacaoOut(
        **base.model_dump(),
        attempts=[
            TentativaOut(
                started_at=t.started_at,
                finished_at=t.finished_at,
                result=t.result,
                error_code=t.error_code,
                error_message=t.error_message,
            )
            for t in tentativas
        ],
        jobs=[
            JobDaPublicacaoOut(id=j.id, state=j.state, attempts=j.attempts, error=j.error)
            for j in jobs
        ],
    )


def _reagenda(session: Session, publicacao: Publication, horario: datetime) -> PublicacaoOut:
    if publicacao.state not in ESTADOS_REAGENDAVEIS:
        raise HTTPException(
            status_code=409,
            detail=f"publicação em {publicacao.state} não pode ser reagendada",
        )
    try:
        cancela_jobs_pendentes(session, publicacao.id)
    except JobEmExecucaoError:
        raise HTTPException(
            status_code=409, detail="publicação com envio em andamento; tente de novo em instantes"
        ) from None
    # UPDATE condicionado ao estado lido: se o tique mudou a publicação no meio, não sobrescreve.
    resultado = session.execute(
        update(Publication)
        .where(Publication.id == publicacao.id, Publication.state == publicacao.state)
        .values(
            scheduled_for=horario.astimezone(UTC),
            state=AGENDADO,
            updated_at=datetime.now(UTC),
            **valores_da_sessao_ao_reagendar(publicacao.network),
        )
    )
    if int(cast(Any, resultado).rowcount) == 0:
        session.rollback()
        raise HTTPException(
            status_code=409, detail="publicação mudou de estado; tente de novo em instantes"
        )
    session.commit()
    session.refresh(publicacao)
    return _saida(session, publicacao)


@router.post("/{publicacao_id}/reagendar", response_model=PublicacaoOut)
def reagendar(publicacao_id: int, corpo: ReagendarIn, session: SessionDep) -> PublicacaoOut:
    publicacao = _publicacao(session, publicacao_id)
    # R11-7: horário passado sairia no ciclo seguinte; o caminho explícito é "Publicar agora".
    # Estado que não se reagenda continua respondendo 409 (em `_reagenda`).
    if publicacao.state in ESTADOS_REAGENDAVEIS and corpo.scheduled_for <= _agora():
        raise HTTPException(status_code=422, detail=HORARIO_JA_PASSOU)
    return _reagenda(session, publicacao, corpo.scheduled_for)


@router.post("/{publicacao_id}/publicar-agora", response_model=PublicacaoOut)
def publicar_agora(publicacao_id: int, session: SessionDep) -> PublicacaoOut:
    """RN-07, "Publicar agora": agenda para agora; o despacho enfileira no próximo ciclo."""
    return _reagenda(session, _publicacao(session, publicacao_id), datetime.now(UTC))


@router.post("/{publicacao_id}/remarcar-proximo-pico", response_model=PublicacaoOut)
def remarcar_proximo_pico(
    publicacao_id: int, session: SessionDep, request: Request
) -> PublicacaoOut:
    """RN-07, "Remarcar para o próximo pico" da rede da publicação (RF-11), livre na conta."""
    publicacao = _publicacao(session, publicacao_id)
    engine = request.app.state.engine
    fuso = settings_store.valor(engine, "timezone")
    rede = publicacao.network
    # Escolher o horário e gravar é um passo só, como no modo automático (R11-8).
    with trava_de_agendamento:
        pico = proximo_pico_livre(
            engine,
            session,
            rede,
            Regra(nome=rede, redes=(rede,)),
            [session.get_one(Account, publicacao.account_id)],
            datetime.now(UTC),
            fuso,
            ignorar_publicacao=publicacao.id,
        )
        if pico is None:
            raise HTTPException(status_code=409, detail="a rede não tem horário de pico cadastrado")
        return _reagenda(session, publicacao, pico)


@router.post("/{publicacao_id}/cancelar", response_model=PublicacaoOut)
def cancelar(publicacao_id: int, session: SessionDep, request: Request) -> PublicacaoOut:
    publicacao = _publicacao(session, publicacao_id)
    if publicacao.state not in ESTADOS_CANCELAVEIS:
        raise HTTPException(
            status_code=409,
            detail=f"publicação em {publicacao.state} não pode ser cancelada",
        )
    # UPDATE condicionado ao estado lido: se o tique mudou a publicação no meio, não sobrescreve.
    resultado = session.execute(
        update(Publication)
        .where(Publication.id == publicacao.id, Publication.state == publicacao.state)
        .values(state=CANCELADO, updated_at=datetime.now(UTC))
    )
    if int(cast(Any, resultado).rowcount) == 0:
        session.rollback()
        raise HTTPException(
            status_code=409, detail="publicação mudou de estado; tente de novo em instantes"
        )
    session.commit()
    # RF-21: cancelar a última pendente pode completar o item; a limpeza roda aqui também.
    try:
        limpar_se_concluido(request.app.state.engine, publicacao.item_id)
    except Exception:
        _log.exception("limpeza do item %s falhou depois do cancelamento", publicacao.item_id)
    session.refresh(publicacao)
    return _saida(session, publicacao)

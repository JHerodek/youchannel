"""Rotas da revisão de um vídeo: ler, editar metadados, aprovar e descartar (RF-05, RN-03, RN-04).

Aprovar grava a decisão e agenda as publicações nas contas conectadas; nada aqui chama a rede.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import cast

from fastapi import APIRouter, HTTPException
from sqlalchemy import Engine, select

from youchannel_engine import review
from youchannel_engine.api.v1.deps import SessionDep
from youchannel_engine.api.v1.schemas import (
    AprovarRequest,
    ItemOut,
    LimitesOut,
    MetadadosIn,
    MetadadosOut,
    RedeSemMetadadosOut,
    RevisaoOut,
    TranscricaoOut,
)
from youchannel_engine.db.models import Item, ItemMetadata, Transcript
from youchannel_engine.jobs.cleanup import limpar_se_concluido
from youchannel_engine.pipeline.automatico import (
    agenda_na_revisao,
    agenda_redes_faltantes,
    redes_a_agendar,
    regra_ativa,
)
from youchannel_engine.pipeline.metadata.limits import limits_for
from youchannel_engine.pipeline.metadata.types import Network, NetworkMetadata

_log = logging.getLogger(__name__)
router = APIRouter(prefix="/videos", tags=["revisao"])


def _limites_out(rede: str) -> LimitesOut | None:
    limites = limits_for(cast(Network, rede))
    if limites is None:
        return None
    return LimitesOut(
        title_max=limites.title_max,
        description_max=limites.description_max,
        tags_total_max=limites.tags_total_max,
        tag_max=limites.tag_max,
        forbidden_chars=limites.forbidden_chars,
        hashtags_max=limites.hashtags_max,
        mentions_max=limites.mentions_max,
        description_utf16=limites.description_utf16,
    )


def _metadados_out(linha: ItemMetadata) -> MetadadosOut:
    return MetadadosOut(
        network=linha.network,
        title=linha.title,
        description=linha.description,
        hashtags=linha.hashtags,
        tags=linha.tags,
        adjusted=linha.adjusted,
        fingerprint=review.impressao_do_texto(linha),
        limits=_limites_out(linha.network),
    )


def _revisao(session: SessionDep, video_id: int) -> RevisaoOut:
    item = session.get(Item, video_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Video not found")
    transcricao = session.scalars(select(Transcript).where(Transcript.item_id == video_id)).first()
    linhas = session.scalars(
        select(ItemMetadata).where(ItemMetadata.item_id == video_id).order_by(ItemMetadata.network)
    ).all()
    redes_da_regra = list(regra_ativa(session).redes)
    sem_metadados = (
        review.redes_sem_metadados(session, video_id)
        if item.state == review.ITEM_PARA_REVISAR
        else []
    )
    return RevisaoOut(
        item=ItemOut.model_validate(item),
        transcript=None if transcricao is None else TranscricaoOut.model_validate(transcricao),
        metadata=[_metadados_out(linha) for linha in linhas],
        rule_networks=redes_da_regra,
        networks_without_metadata=[
            RedeSemMetadadosOut(network=rede, limits=_limites_out(rede)) for rede in sem_metadados
        ],
        networks_to_schedule=(
            redes_a_agendar(session, video_id) if item.state == review.ITEM_APROVADO else []
        ),
    )


def _traduz(erro: Exception) -> HTTPException:
    if isinstance(erro, LookupError):
        return HTTPException(status_code=404, detail=str(erro))
    if isinstance(erro, review.AcaoInvalidaError):
        return HTTPException(status_code=409, detail=str(erro))
    return HTTPException(status_code=422, detail=str(erro))


@router.get("/{video_id}/revisao", response_model=RevisaoOut)
def ler(video_id: int, session: SessionDep) -> RevisaoOut:
    return _revisao(session, video_id)


@router.put("/{video_id}/metadados/{rede}", response_model=RevisaoOut)
def editar(video_id: int, rede: str, corpo: MetadadosIn, session: SessionDep) -> RevisaoOut:
    novo = NetworkMetadata(
        title=corpo.title.strip(),
        description=corpo.description,
        hashtags=[h.strip() for h in corpo.hashtags],
        tags=[t.strip() for t in corpo.tags],
    )
    try:
        review.edita_metadados(session, video_id, rede, novo)
    except (LookupError, review.AcaoInvalidaError, review.DadosInvalidosError) as erro:
        raise _traduz(erro) from erro
    return _revisao(session, video_id)


@router.post("/{video_id}/aprovar", response_model=RevisaoOut)
def aprovar(video_id: int, corpo: AprovarRequest, session: SessionDep) -> RevisaoOut:
    try:
        agora = datetime.now(UTC)
        item = review.aprova(
            session,
            video_id,
            corpo.scheduled_for,
            agora=agora,
            impressoes=corpo.text_fingerprints,
        )
        sem_conta = agenda_na_revisao(
            session, video_id, item.scheduled_for or corpo.scheduled_for, agora
        )
    except (LookupError, review.AcaoInvalidaError, review.DadosInvalidosError) as erro:
        raise _traduz(erro) from erro
    # Item que voltou à Revisão com tudo já publicado não ganha publicação: conclui aqui (R12-30).
    try:
        limpar_se_concluido(cast(Engine, session.get_bind()), video_id)
    except Exception:
        _log.exception("limpeza do item %s falhou depois da aprovação", video_id)
    session.expire_all()
    resposta = _revisao(session, video_id)
    resposta.networks_without_account = sem_conta
    return resposta


@router.post("/{video_id}/agendar-redes-faltantes", response_model=RevisaoOut)
def agendar_redes_faltantes(
    video_id: int, corpo: AprovarRequest, session: SessionDep
) -> RevisaoOut:
    try:
        sem_conta = agenda_redes_faltantes(
            session, video_id, corpo.scheduled_for, datetime.now(UTC)
        )
    except (LookupError, review.AcaoInvalidaError, review.DadosInvalidosError) as erro:
        raise _traduz(erro) from erro
    resposta = _revisao(session, video_id)
    resposta.networks_without_account = sem_conta
    return resposta


@router.post("/{video_id}/descartar", response_model=RevisaoOut)
def descartar(video_id: int, session: SessionDep) -> RevisaoOut:
    try:
        review.descarta(session, video_id)
    except (LookupError, review.AcaoInvalidaError) as erro:
        raise _traduz(erro) from erro
    return _revisao(session, video_id)

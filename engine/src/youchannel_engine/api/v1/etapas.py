"""Rotas das etapas de edição de um vídeo (RF-22, F4-T06).

Ler mostra o estado de cada etapa. Gravar troca a escolha do vídeo e refaz só as etapas de edição
(corte, reenquadramento, legendas, quadros e capa): os metadados não são gerados de novo, então
o texto editado pelo usuário e o LLM ficam intactos.
"""

from __future__ import annotations

from typing import Any, cast

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import exists, select, update
from sqlalchemy.orm import Session

from youchannel_engine.api.v1.deps import QueueDep, SessionDep
from youchannel_engine.db.models import Item, Job, Publication, Transcript
from youchannel_engine.jobs.chain import (
    KIND_CORTAR_SILENCIOS,
    KIND_LEGENDAR,
    KIND_METADADOS,
    KIND_QUADROS,
    KIND_REENQUADRAR,
)
from youchannel_engine.jobs.cleanup import ITEM_CONCLUIDO
from youchannel_engine.jobs.queue import JobState
from youchannel_engine.pipeline.edit.etapas import etapas_do_item, salva_etapas_do_item
from youchannel_engine.review import ITEM_DESCARTADO
from youchannel_engine.scheduler.dispatch import (
    ENFILEIRADA,
    PUBLICANDO,
    REDES_COM_SESSAO_ANTERIOR,
)

router = APIRouter(prefix="/videos", tags=["etapas"])

# Jobs de edição ainda não terminados: enquanto houver um, a cadeia do item está em andamento.
# `metadados` conta: ao terminar, enfileira os quadros (R18-02).
KINDS_DA_EDICAO_PENDENTE = (
    KIND_CORTAR_SILENCIOS,
    KIND_REENQUADRAR,
    KIND_LEGENDAR,
    KIND_METADADOS,
    KIND_QUADROS,
)
_ESTADOS_PENDENTES = (
    JobState.NA_FILA,
    JobState.EM_EXECUCAO,
    JobState.AGUARDANDO_QUOTA,
    JobState.PAUSADO,
)
_PUBLICACAO_EM_ENVIO = (
    "o vídeo tem publicação enfileirada ou em andamento; aguarde o envio terminar"
)
EDICAO_EM_ANDAMENTO = "já há uma edição em andamento para este vídeo"
# Item encerrado não é limpo de novo (RF-21): refazer a edição deixaria derivados para trás.
_ESTADOS_ENCERRADOS = (ITEM_CONCLUIDO, ITEM_DESCARTADO)


class EstadoDaEtapaOut(BaseModel):
    ativa: bool
    personalizada: bool


class EtapasOut(BaseModel):
    etapas: dict[str, EstadoDaEtapaOut]


class EtapasIn(BaseModel):
    # Por etapa: true/false para este vídeo, ou null para voltar ao padrão das Configurações.
    etapas: dict[str, bool | None] = Field(default_factory=dict)


def _saida(request: Request, video_id: int) -> EtapasOut:
    estado = etapas_do_item(request.app.state.engine, video_id)
    return EtapasOut(etapas={k: EstadoDaEtapaOut(**v) for k, v in estado.items()})


@router.get("/{video_id}/etapas", response_model=EtapasOut)
def ler(video_id: int, request: Request, session: SessionDep) -> EtapasOut:
    if session.get(Item, video_id) is None:
        raise HTTPException(status_code=404, detail=f"item {video_id} não existe")
    return _saida(request, video_id)


@router.put("/{video_id}/etapas", response_model=EtapasOut)
def gravar(
    video_id: int,
    corpo: EtapasIn,
    request: Request,
    session: SessionDep,
    fila: QueueDep,
) -> EtapasOut:
    item = session.get(Item, video_id)
    if item is None:
        raise HTTPException(status_code=404, detail=f"item {video_id} não existe")
    if not _transcrito(session, video_id):
        raise HTTPException(status_code=409, detail="o vídeo ainda não foi transcrito")
    if _edicao_pendente(session, video_id):
        raise HTTPException(status_code=409, detail=EDICAO_EM_ANDAMENTO)
    if _publicacao_ativa(session, video_id) or not _trava_sem_publicacao_ativa(session, video_id):
        raise HTTPException(status_code=409, detail=_PUBLICACAO_EM_ENVIO)
    # De novo, já com a trava de escrita: outra troca pode ter enfileirado a edição depois da
    # primeira leitura (R12-15).
    if _edicao_pendente(session, video_id):
        raise HTTPException(status_code=409, detail=EDICAO_EM_ANDAMENTO)
    # Também com a trava: o descarte ou a limpeza pode ter encerrado o item (RN-05).
    estado = session.scalar(select(Item.state).where(Item.id == video_id))
    if estado in _ESTADOS_ENCERRADOS:
        raise HTTPException(
            status_code=409, detail=f"item está em '{estado}'; as etapas não mudam mais"
        )
    try:
        # Na conexão da sessão: grava na mesma transação que segura a trava de escrita.
        salva_etapas_do_item(session.connection(), video_id, corpo.etapas)
    except ValueError as erro:
        raise HTTPException(status_code=422, detail=str(erro)) from erro
    _descarta_sessoes_de_envio(session, video_id)
    # Só as etapas de edição rodam de novo: `so_edicao` faz a cadeia pular os metadados (LLM).
    # O job entra na mesma transação das etapas: uma queda não deixa um sem o outro (R12-6).
    fila.enqueue(video_id, KIND_CORTAR_SILENCIOS, {"so_edicao": True}, conexao=session.connection())
    session.commit()
    return _saida(request, video_id)


def _descarta_sessoes_de_envio(session: Session, video_id: int) -> None:
    """A refeitura troca o derivado: a sessão de envio do que ainda não foi enviado não vale mais.

    No YouTube, no Instagram e no TikTok a rede pode já ter aceitado o envio antigo (resposta
    perdida): a sessão, o contêiner ou o publish_id fica em `previous_upload_url`, para o envio
    conferir antes de criar outro (R8-2, R9-2). `external_id` não é tocado (RN-11).
    """
    pendentes = (
        Publication.item_id == video_id,
        Publication.external_id.is_(None),
        Publication.upload_url.is_not(None),
    )
    session.execute(
        update(Publication)
        .where(*pendentes, Publication.network.in_(REDES_COM_SESSAO_ANTERIOR))
        .values(upload_url=None, previous_upload_url=Publication.upload_url)
    )
    session.execute(update(Publication).where(*pendentes).values(upload_url=None))


def _transcrito(session: Session, video_id: int) -> bool:
    return (
        session.scalars(select(Transcript.id).where(Transcript.item_id == video_id)).first()
        is not None
    )


def _edicao_pendente(session: Session, video_id: int) -> bool:
    return (
        session.scalars(
            select(Job.id).where(
                Job.item_id == video_id,
                Job.kind.in_(KINDS_DA_EDICAO_PENDENTE),
                Job.state.in_(_ESTADOS_PENDENTES),
            )
        ).first()
        is not None
    )


def _trava_sem_publicacao_ativa(session: Session, video_id: int) -> bool:
    """UPDATE condicionado (R10-17): só passa se nenhuma publicação entrou em envio após a leitura.

    Não muda dados; toma a trava de escrita do SQLite, que impede a passagem a `publicando` até
    a confirmação da troca de etapas.
    """
    ativa = exists().where(
        Publication.item_id == video_id,
        Publication.state.in_((ENFILEIRADA, PUBLICANDO)),
    )
    resultado = session.execute(
        update(Item).where(Item.id == video_id, ~ativa).values(etapas=Item.etapas)
    )
    return int(cast(Any, resultado).rowcount) == 1


def _publicacao_ativa(session: Session, video_id: int) -> bool:
    # Refazer a edição agora trocaria o derivado que o adaptador está lendo ou vai ler (RN-11).
    return (
        session.scalars(
            select(Publication.id).where(
                Publication.item_id == video_id,
                Publication.state.in_((ENFILEIRADA, PUBLICANDO)),
            )
        ).first()
        is not None
    )

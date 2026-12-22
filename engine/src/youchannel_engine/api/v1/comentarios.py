"""Rotas da aba Comentários (RF-34, F6-2-T04): análise do canal e de cada vídeo, e "Analisar agora".

Contagens e exemplos vêm do banco local. Os exemplos são até 3 textos por categoria e por vídeo,
do mais novo para o mais antigo. Nenhum dado do autor é lido ou devolvido (RN-18).
"""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, date, datetime, time, timedelta
from typing import Annotated, Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from youchannel_engine import settings_store
from youchannel_engine.api.v1.deps import SessionDep
from youchannel_engine.comments.analysis.job import (
    KIND_ANALISAR_COMENTARIOS,
    analise_semanal_ligada,
)
from youchannel_engine.comments.coleta import KIND_COLETAR_COMENTARIOS, coleta_com_conta
from youchannel_engine.db.models import ClassificacaoDoComentario, Comentario, Job, TemaSugerido
from youchannel_engine.jobs.queue import JobState
from youchannel_engine.jobs.rotinas import KIND_ANALISAR_COMENTARIOS_SEMANAL

router = APIRouter(prefix="/comentarios", tags=["comentários"])
EXEMPLOS_POR_CATEGORIA = 3


class TemaOut(BaseModel):
    tema: str
    mencoes: int
    exemplos: list[str]


class VideoOut(BaseModel):
    video_id: str
    categorias: dict[str, int]
    exemplos: dict[str, list[str]]


class AnaliseOut(BaseModel):
    inicio: date | None
    fim: date | None
    categorias: dict[str, int]
    temas: list[TemaOut]
    videos: list[VideoOut]
    ultima_coleta: datetime | None
    ultima_analise: datetime | None
    analise_semanal: bool


class AnaliseAceitaOut(BaseModel):
    job_id: int


def _no_periodo(consulta: Any, inicio: date | None, fim: date | None, fuso: ZoneInfo) -> Any:
    """Os dias do período começam e terminam à meia-noite do fuso do usuário (RN-09)."""
    if inicio is not None:
        consulta = consulta.where(
            Comentario.publicado_em >= datetime.combine(inicio, time.min, fuso)
        )
    if fim is not None:
        limite = datetime.combine(fim + timedelta(days=1), time.min, fuso)
        consulta = consulta.where(Comentario.publicado_em < limite)
    return consulta


def _ultimo(session: Session, coluna: Any) -> datetime | None:
    valor = session.scalar(select(func.max(coluna)))
    return valor if valor is None else valor.replace(tzinfo=UTC) if valor.tzinfo is None else valor


def _ultima_coleta(session: Session) -> datetime | None:
    """Fim do último job de coleta concluído (R16-03).

    Sem nenhum (só coleta interrompida, ex.: por quota), vale a do comentário mais recente.
    """
    valor = session.scalar(
        select(func.max(Job.updated_at)).where(
            Job.kind == KIND_COLETAR_COMENTARIOS,
            Job.state == JobState.CONCLUIDO,
            coleta_com_conta(),
        )
    )
    if valor is None:
        return _ultimo(session, Comentario.coletado_em)
    return valor if valor.tzinfo is not None else valor.replace(tzinfo=UTC)


@router.get("/analise", response_model=AnaliseOut)
def ler_analise(
    request: Request,
    session: SessionDep,
    inicio: Annotated[date | None, Query()] = None,
    fim: Annotated[date | None, Query()] = None,
) -> AnaliseOut:
    """Contagens e exemplos do período (por data de publicação do comentário)."""
    if inicio is not None and fim is not None and fim < inicio:
        inicio, fim = fim, inicio  # período invertido vira o período certo
    fuso = ZoneInfo(settings_store.valor(request.app.state.engine, "timezone"))

    linhas = session.execute(
        _no_periodo(
            select(Comentario, ClassificacaoDoComentario.categoria)
            .join(
                ClassificacaoDoComentario,
                ClassificacaoDoComentario.comentario_id == Comentario.id,
            )
            .order_by(Comentario.publicado_em.desc(), Comentario.id.desc()),
            inicio,
            fim,
            fuso,
        )
    ).all()

    categorias: dict[str, int] = defaultdict(int)
    por_video: dict[str, dict[str, Any]] = {}
    for comentario, categoria in linhas:
        categorias[categoria] += 1  # contagem local
        video = por_video.setdefault(
            comentario.id_video_externo,
            {"categorias": defaultdict(int), "exemplos": defaultdict(list)},
        )
        video["categorias"][categoria] += 1
        if len(video["exemplos"][categoria]) < EXEMPLOS_POR_CATEGORIA:
            video["exemplos"][categoria].append(comentario.texto)

    temas = session.scalars(
        select(TemaSugerido).order_by(TemaSugerido.mencoes.desc(), TemaSugerido.id)
    ).all()

    return AnaliseOut(
        inicio=inicio,
        fim=fim,
        categorias=dict(categorias),
        temas=[TemaOut(tema=t.tema, mencoes=t.mencoes, exemplos=list(t.exemplos)) for t in temas],
        videos=[
            VideoOut(
                video_id=video_id,
                categorias=dict(dados["categorias"]),
                exemplos=dict(dados["exemplos"]),
            )
            for video_id, dados in por_video.items()
        ],
        ultima_coleta=_ultima_coleta(session),
        ultima_analise=_ultimo(session, ClassificacaoDoComentario.analisado_em),
        analise_semanal=analise_semanal_ligada(session),
    )


@router.post("/analisar", response_model=AnaliseAceitaOut, status_code=202)
def analisar_agora(request: Request, session: SessionDep) -> AnaliseAceitaOut:
    """ "Analisar agora": enfileira. O LLM só é chamado com comentário novo ou tema pendente.

    Com uma análise já na fila ou em execução, devolve o job dela. A semanal desligada não vale:
    ela terminaria sem analisar.
    """
    semanal = (KIND_ANALISAR_COMENTARIOS_SEMANAL,) if analise_semanal_ligada(session) else ()
    job_id = request.app.state.queue.enqueue_unless_active(KIND_ANALISAR_COMENTARIOS, semanal)
    return AnaliseAceitaOut(job_id=job_id)

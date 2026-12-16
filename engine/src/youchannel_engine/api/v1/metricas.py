"""Rotas de métricas (RF-26): ler a última coleta de cada publicação e pedir uma coleta nova.

As rotas só leem a tabela e enfileiram o job `coletar_metricas`; a rede é consultada pelo job.
"""

from __future__ import annotations

from datetime import UTC, date, datetime

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import select

from youchannel_engine.api.v1.deps import QueueDep, SessionDep
from youchannel_engine.db.models import ItemMetadata, MetricaDaPublicacao, Publication
from youchannel_engine.jobs.metricas import REDE_DAS_METRICAS, enfileira_coleta

router = APIRouter(prefix="/metricas", tags=["metricas"])


class MetricaOut(BaseModel):
    publicacao_id: int
    video_id: str
    titulo: str | None
    inicio: date
    fim: date
    coletado_em: datetime
    valores: dict[str, float]


class ListaMetricasOut(BaseModel):
    ultima_coleta: datetime | None
    itens: list[MetricaOut]


class ColetaOut(BaseModel):
    job_id: int


@router.get("", response_model=ListaMetricasOut)
def listar(session: SessionDep) -> ListaMetricasOut:
    """A coleta mais recente de cada publicação do YouTube, a mais nova primeiro."""
    linhas = session.execute(
        select(MetricaDaPublicacao, Publication, ItemMetadata.title)
        .join(Publication, Publication.id == MetricaDaPublicacao.publication_id)
        .outerjoin(ItemMetadata, ItemMetadata.id == Publication.metadata_id)
        .where(Publication.network == REDE_DAS_METRICAS)
        .order_by(MetricaDaPublicacao.coletado_em.desc(), MetricaDaPublicacao.id.desc())
    ).all()
    vistos: set[int] = set()
    itens: list[MetricaOut] = []
    for metrica, publicacao, titulo in linhas:
        if publicacao.id in vistos or publicacao.external_id is None:
            continue
        vistos.add(publicacao.id)
        itens.append(
            MetricaOut(
                publicacao_id=publicacao.id,
                video_id=publicacao.external_id,
                titulo=titulo,
                inicio=metrica.inicio,
                fim=metrica.fim,
                coletado_em=metrica.coletado_em,
                valores=metrica.valores,
            )
        )
    ultima = max((item.coletado_em for item in itens), default=None)
    return ListaMetricasOut(ultima_coleta=ultima, itens=itens)


@router.post("/coleta", status_code=202, response_model=ColetaOut)
def pedir_coleta(fila: QueueDep) -> ColetaOut:
    """Enfileira uma coleta nova; o resultado aparece na lista quando o job terminar."""
    return ColetaOut(job_id=enfileira_coleta(fila, datetime.now(UTC)))

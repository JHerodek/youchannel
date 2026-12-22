"""Job `coletar_metricas`: grava as métricas das publicações do YouTube (RF-26).

Para cada publicação publicada no YouTube, consulta os últimos 30 dias até ontem (a doc só traz
dados até o último dia com todas as métricas) e grava uma linha com a data da coleta. Quota
esgotada sobe para a fila (`aguardando_quota`) e para o job; uma recusa ou um ID inválido não para
as outras publicações. As linhas já gravadas ficam. Se todas as consultadas forem recusadas por
falta de permissão, o job falha, para o motivo não ficar só no resultado (R16-02).
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Protocol

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from youchannel_engine.db.models import MetricaDaPublicacao, Publication
from youchannel_engine.jobs.errors import TemporaryJobError
from youchannel_engine.jobs.queue import JobQueue
from youchannel_engine.jobs.worker import Handler, JobContext
from youchannel_engine.publishers.youtube import (
    MetricasDoVideo,
    PermissaoInsuficienteError,
    PublisherRejectedError,
)

logger = logging.getLogger(__name__)

KIND_COLETAR_METRICAS = "coletar_metricas"
REDE_DAS_METRICAS = "youtube"
PUBLICADO = "publicado"
JANELA_DIAS = 30
MENSAGEM_SEM_PERMISSAO = "conta sem permissão de métricas: reconecte o YouTube"


class ColetorDeMetricas(Protocol):
    def metricas(
        self,
        token: str,
        video_id: str,
        inicio: date,
        fim: date,
        coletado_em: datetime | None = None,
    ) -> MetricasDoVideo: ...


def _agora_utc() -> datetime:
    return datetime.now(UTC)


def enfileira_coleta(fila: JobQueue, agora: datetime) -> int:
    """Enfileira uma coleta de métricas (sem item: o job é das publicações)."""
    return fila.enqueue(None, KIND_COLETAR_METRICAS, None, now=agora)


def criar_handler_coletar_metricas(
    engine: Engine,
    coletor: ColetorDeMetricas,
    token_de: Callable[[int], str],
    agora: Callable[[], datetime] = _agora_utc,
) -> Handler:
    def coletar(ctx: JobContext) -> None:
        momento = agora()
        fim = momento.date() - timedelta(days=1)
        inicio = fim - timedelta(days=JANELA_DIAS - 1)
        with Session(engine) as session:
            alvos = [
                (publicacao.id, publicacao.external_id, publicacao.account_id)
                for publicacao in session.scalars(
                    select(Publication).where(
                        Publication.network == REDE_DAS_METRICAS,
                        Publication.state == PUBLICADO,
                        Publication.external_id.is_not(None),
                    )
                )
                if publicacao.external_id is not None
            ]
        # Um token por conta (FC2-T10): cada vídeo é lido com o token da conta que o publicou.
        # Conta sem token (desconectada ou token indisponível) é pulada, sem derrubar o job.
        tokens: dict[int, str | None] = {}
        coletadas = 0
        recusadas = 0
        sem_token = 0
        sem_permissao = 0
        for posicao, (publicacao_id, video_id, conta_id) in enumerate(alvos, start=1):
            if conta_id not in tokens:
                try:
                    tokens[conta_id] = token_de(conta_id)
                except TemporaryJobError:
                    logger.warning("metrics skipped: no token for account %s", conta_id)
                    tokens[conta_id] = None
            token = tokens[conta_id]
            if token is None:
                sem_token += 1
                continue
            try:
                resultado = coletor.metricas(token, video_id, inicio, fim, coletado_em=momento)
            except (PublisherRejectedError, ValueError) as exc:
                recusadas += 1
                if isinstance(exc, PermissaoInsuficienteError):
                    sem_permissao += 1
                continue
            with Session(engine) as session:
                session.add(
                    MetricaDaPublicacao(
                        publication_id=publicacao_id,
                        inicio=inicio,
                        fim=fim,
                        coletado_em=momento,
                        valores=resultado.valores,
                    )
                )
                session.commit()
            coletadas += 1
            ctx.report_progress(int(100 * posicao / len(alvos)))
        if sem_permissao and sem_permissao == recusadas and not coletadas:
            raise PermissaoInsuficienteError(MENSAGEM_SEM_PERMISSAO)
        ctx.set_result({"coletadas": coletadas, "recusadas": recusadas, "sem_token": sem_token})

    return coletar

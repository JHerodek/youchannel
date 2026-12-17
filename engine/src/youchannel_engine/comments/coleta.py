"""Job `coletar_comentarios`: coleta incremental dos comentários do canal (RF-32, RN-18, RN-20).

- Incremental: a API lista do mais novo para o mais antigo; a coleta para na primeira conversa já
  guardada. Sem novidades, não grava nada.
- Prioridade (RN-20): se há publicação pronta na fila, a coleta não gasta quota agora e volta
  depois (`aguardando_quota`, sem contar como falha).
- Quota: ao primeiro erro de quota a coleta para; as páginas já lidas ficam gravadas.
- Sem dados do autor (RN-18): o modelo `Comentario` não tem coluna para isso.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Protocol

from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from youchannel_engine.comments.youtube import (
    ComentarioColetado,
    ConversaColetada,
    PaginaDeComentarios,
)
from youchannel_engine.db.models import Account, Comentario, Job
from youchannel_engine.jobs.errors import QuotaExceededError
from youchannel_engine.jobs.queue import PRONTOS, JobQueue
from youchannel_engine.jobs.worker import Handler, JobContext
from youchannel_engine.scheduler.dispatch import KIND_PUBLICAR

KIND_COLETAR_COMENTARIOS = "coletar_comentarios"
REDE_DOS_COMENTARIOS = "youtube"
CONTA_CONECTADA = "conectada"
ADIAMENTO_POR_PUBLICACAO = timedelta(hours=1)


class ColetorDePaginas(Protocol):
    def pagina(
        self, token: str, canal_id: str, pagina_token: str | None = None
    ) -> PaginaDeComentarios: ...


def _agora_utc() -> datetime:
    return datetime.now(UTC)


def enfileira_coleta_de_comentarios(fila: JobQueue, agora: datetime) -> int:
    """Enfileira uma coleta (o job não é de um item: é do canal)."""
    return fila.enqueue(None, KIND_COLETAR_COMENTARIOS, None, now=agora)


def canal_do_youtube(engine: Engine) -> str | None:
    with Session(engine) as session:
        conta = session.scalar(
            select(Account).where(
                Account.network == REDE_DOS_COMENTARIOS, Account.state == CONTA_CONECTADA
            )
        )
        return conta.external_id if conta is not None else None


def _publicacao_pronta(session: Session, momento: datetime) -> bool:
    total = session.scalar(
        select(func.count())
        .select_from(Job)
        .where(
            Job.kind == KIND_PUBLICAR,
            Job.state.in_(PRONTOS),
            Job.next_run_at <= momento,
        )
    )
    return bool(total)


def _ids_conhecidos(session: Session) -> set[str]:
    return set(
        session.scalars(
            select(Comentario.id_externo).where(Comentario.rede == REDE_DOS_COMENTARIOS)
        ).all()
    )


def _linha(comentario: ComentarioColetado, momento: datetime) -> Comentario:
    return Comentario(
        rede=REDE_DOS_COMENTARIOS,
        id_externo=comentario.id_externo,
        id_video_externo=comentario.id_video_externo,
        id_pai=comentario.id_pai,
        texto=comentario.texto,
        publicado_em=comentario.publicado_em,
        curtidas=comentario.curtidas,
        coletado_em=momento,
    )


def _novas(
    conversas: tuple[ConversaColetada, ...], conhecidos: set[str]
) -> tuple[list[ConversaColetada], bool]:
    """Conversas ainda não guardadas (com as respostas novas) e se a coleta deve parar aqui."""
    novas: list[ConversaColetada] = []
    for conversa in conversas:
        if conversa.comentario.id_externo in conhecidos:
            return novas, True
        respostas = tuple(r for r in conversa.respostas if r.id_externo not in conhecidos)
        novas.append(ConversaColetada(conversa.comentario, respostas))
    return novas, False


def criar_handler_coletar_comentarios(
    engine: Engine,
    coletor: ColetorDePaginas,
    token_de: Callable[[str], str],
    canal_de: Callable[[], str | None],
    agora: Callable[[], datetime] = _agora_utc,
) -> Handler:
    def coletar(ctx: JobContext) -> None:
        momento = agora()
        with Session(engine) as session:
            if _publicacao_pronta(session, momento):
                raise QuotaExceededError(
                    "publicação pronta na fila: coleta adiada (RN-20)",
                    momento + ADIAMENTO_POR_PUBLICACAO,
                )
            conhecidos = _ids_conhecidos(session)
        canal = canal_de()
        if canal is None:
            ctx.set_result({"novos": 0, "motivo": "sem canal do YouTube conectado"})
            return
        token = token_de(REDE_DOS_COMENTARIOS)
        novos = 0
        pagina_token: str | None = None
        while True:
            pagina = coletor.pagina(token, canal, pagina_token)
            a_gravar, parar = _novas(pagina.conversas, conhecidos)
            with Session(engine) as session:
                for conversa in a_gravar:
                    for comentario in (conversa.comentario, *conversa.respostas):
                        session.add(_linha(comentario, momento))
                        conhecidos.add(comentario.id_externo)
                        novos += 1
                session.commit()
            if parar or not pagina.proxima:
                break
            pagina_token = pagina.proxima
        ctx.set_result({"novos": novos})

    return coletar

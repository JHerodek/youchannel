"""Job `coletar_comentarios`: coleta incremental dos comentários do canal (RF-32, RN-18, RN-20).

- Incremental: a API lista do mais novo para o mais antigo; a coleta para na primeira conversa já
  guardada. Sem novidades, não grava nada. Das conversas já guardadas que vierem na página lida,
  só as respostas novas são gravadas (R16-03).
- Prioridade (RN-20): se há publicação pronta na fila, a coleta não gasta quota agora e volta
  depois (`aguardando_quota`, sem contar como falha).
- Quota: ao primeiro erro de quota a coleta para; as páginas já lidas ficam gravadas e o
  `pageToken` da página que falhou fica pendente (`settings`): a coleta seguinte olha o topo e
  retoma dali, sem refazer o que já foi gravado (R5-B3). No Instagram o mesmo vale por vídeo,
  guardando a URL da página (sem o token) em uma chave própria (R6-3).
- A próxima página fica pendente na mesma transação dos comentários da atual: fechar o app no
  meio não perde as que faltam (R10-1).
- A recusa de uma mídia do Instagram não impede a coleta das seguintes (R10-1); se todas forem
  recusadas, o job falha, para o motivo não ficar só no log (R10-14).
- Pendência recusada de vez pela rede (ex.: `pageToken` inválido) é descartada; a do YouTube é
  por canal, e a falha do YouTube não impede a coleta do Instagram (R7-4).
- Sem dados do autor (RN-18): o modelo `Comentario` não tem coluna para isso.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import partial
from typing import Protocol

from sqlalchemy import ColumnElement, Engine, func, or_, select
from sqlalchemy.orm import Session

from youchannel_engine.comments.instagram import ColetorDeComentariosInstagram, sem_token
from youchannel_engine.comments.youtube import (
    ComentarioColetado,
    ConversaColetada,
    ErroDeComentarios,
    PaginaDeComentarios,
)
from youchannel_engine.db.models import Account, Comentario, Job, Setting
from youchannel_engine.jobs.errors import QuotaExceededError
from youchannel_engine.jobs.queue import PRONTOS, JobQueue, JobState
from youchannel_engine.jobs.worker import Handler, JobContext
from youchannel_engine.scheduler.dispatch import KIND_PUBLICAR

KIND_COLETAR_COMENTARIOS = "coletar_comentarios"
REDE_DOS_COMENTARIOS = "youtube"
REDE_INSTAGRAM = "instagram"
CONTA_CONECTADA = "conectada"
ADIAMENTO_POR_PUBLICACAO = timedelta(hours=1)
CHAVE_PENDENTES_YOUTUBE = "coleta_comentarios_youtube_pendentes"  # + ":<id do canal>"
CHAVE_PENDENTES_INSTAGRAM = "coleta_comentarios_instagram_pendentes"  # + ":<id do vídeo>"
MENSAGEM_INSTAGRAM_RECUSADO = "A coleta do Instagram foi recusada pela API"
# Marca no resultado do job que rodou sem conta conectada: não coletou nada (R16-03).
RESULTADO_SEM_CONTA = "sem_conta"


logger = logging.getLogger(__name__)


class ColetorDePaginas(Protocol):
    def pagina(
        self, token: str, canal_id: str, pagina_token: str | None = None
    ) -> PaginaDeComentarios: ...


def _agora_utc() -> datetime:
    return datetime.now(UTC)


def enfileira_coleta_de_comentarios(fila: JobQueue, agora: datetime) -> int:
    """Enfileira uma coleta (o job não é de um item: é do canal)."""
    return fila.enqueue(None, KIND_COLETAR_COMENTARIOS, None, now=agora)


def conta_conectada(engine: Engine, rede: str) -> str | None:
    """ID externo da conta conectada da rede (canal do YouTube ou usuário da Meta)."""
    with Session(engine) as session:
        conta = session.scalar(
            select(Account).where(Account.network == rede, Account.state == CONTA_CONECTADA)
        )
        return conta.external_id if conta is not None else None


def _id_da_conta_conectada(engine: Engine, rede: str) -> int | None:
    """ID da mesma conta que `conta_conectada` escolhe, para buscar o token dela (FC2-T10)."""
    with Session(engine) as session:
        conta = session.scalar(
            select(Account).where(Account.network == rede, Account.state == CONTA_CONECTADA)
        )
        return conta.id if conta is not None else None


def ig_user_id_conectado(
    engine: Engine, token_de: Callable[[int], str], resolver: Callable[[str], str]
) -> str | None:
    """IG User ID da conta do Instagram conectada, ou None sem conta.

    O `external_id` guardado é o do usuário da Meta (`/me`), que não serve em `/{id}/media`.
    """
    conta = _id_da_conta_conectada(engine, REDE_INSTAGRAM)
    return None if conta is None else resolver(token_de(conta))


def canal_do_youtube(engine: Engine) -> str | None:
    return conta_conectada(engine, REDE_DOS_COMENTARIOS)


def ha_conta_conectada(engine: Engine) -> bool:
    """Se há de onde coletar: canal do YouTube ou conta do Instagram conectados."""
    return (
        canal_do_youtube(engine) is not None
        or _id_da_conta_conectada(engine, REDE_INSTAGRAM) is not None
    )


def coleta_com_conta() -> ColumnElement[bool]:
    """Filtro dos jobs de coleta, tirando os que terminaram sem conta conectada."""
    return or_(
        Job.state != JobState.CONCLUIDO,
        Job.result[RESULTADO_SEM_CONTA].as_boolean().is_not(True),
    )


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


def _ids_conhecidos(session: Session, rede: str) -> set[str]:
    return set(session.scalars(select(Comentario.id_externo).where(Comentario.rede == rede)).all())


def _ler_pendentes(session: Session, chave: str) -> list[str]:
    linha = session.get(Setting, chave)
    if linha is None:
        return []
    try:
        valor = json.loads(linha.value)
    except ValueError:
        return []
    return [t for t in valor if isinstance(t, str)] if isinstance(valor, list) else []


def _anotar_pendentes(session: Session, chave: str, pendentes: list[str]) -> None:
    """Anota a pendência na transação de `session`, sem confirmar."""
    linha = session.get(Setting, chave)
    if not pendentes:
        if linha is not None:
            session.delete(linha)
    elif linha is None:
        session.add(Setting(key=chave, value=json.dumps(pendentes)))
    else:
        linha.value = json.dumps(pendentes)


def _gravar_pendentes(engine: Engine, chave: str, pendentes: list[str]) -> None:
    with Session(engine) as session:
        _anotar_pendentes(session, chave, pendentes)
        session.commit()


def _a_retomar(inicios: list[str | None]) -> list[str]:
    """O que fica guardado dos trechos que faltam ler (o topo não se guarda)."""
    return [sem_token(t) for t in inicios if t is not None]


def _migrar_pendentes_sem_canal(engine: Engine, chave_do_canal: str) -> None:
    """Passa a pendência da chave antiga, sem canal, para a do canal conectado (R7-4).

    Se o token for de outro canal e a API o recusar, ele é descartado na própria coleta.
    """
    with Session(engine) as session:
        antigos = _ler_pendentes(session, CHAVE_PENDENTES_YOUTUBE)
        atuais = _ler_pendentes(session, chave_do_canal)
    if antigos:
        _gravar_pendentes(engine, chave_do_canal, list(dict.fromkeys(atuais + antigos)))
        _gravar_pendentes(engine, CHAVE_PENDENTES_YOUTUBE, [])


def _linha(rede: str, comentario: ComentarioColetado, momento: datetime) -> Comentario:
    return Comentario(
        rede=rede,
        id_externo=comentario.id_externo,
        id_video_externo=comentario.id_video_externo,
        id_pai=comentario.id_pai,
        texto=comentario.texto,
        publicado_em=comentario.publicado_em,
        curtidas=comentario.curtidas,
        coletado_em=momento,
    )


def _novos(
    conversas: tuple[ConversaColetada, ...], conhecidos: set[str]
) -> tuple[list[ComentarioColetado], bool]:
    """Comentários ainda não guardados de uma página e se a coleta deve parar aqui.

    A partir da primeira conversa já guardada (EF-Q35), a página ainda dá as respostas novas das
    conversas conhecidas; as desconhecidas ficam de fora e nenhuma outra página é pedida.
    """
    novos: list[ComentarioColetado] = []
    parar = False
    for conversa in conversas:
        conhecida = conversa.comentario.id_externo in conhecidos
        parar = parar or conhecida
        if parar and not conhecida:
            continue
        if not conhecida:
            novos.append(conversa.comentario)
        novos.extend(r for r in conversa.respostas if r.id_externo not in conhecidos)
    return novos, parar


def _anotando(
    buscar: Callable[[str | None], PaginaDeComentarios],
    lidas: list[PaginaDeComentarios],
    pagina_token: str | None,
) -> PaginaDeComentarios:
    """Busca a página e a anota em `lidas`: mídia com alguma página lida não conta como recusada."""
    pagina = buscar(pagina_token)
    lidas.append(pagina)
    return pagina


@dataclass(frozen=True, slots=True)
class FonteDoInstagram:
    coletor: ColetorDeComentariosInstagram
    token_de: Callable[[int], str]
    conta_de: Callable[[], str | None]


def criar_handler_coletar_comentarios(
    engine: Engine,
    coletor: ColetorDePaginas,
    token_de: Callable[[int], str],
    canal_de: Callable[[], str | None],
    agora: Callable[[], datetime] = _agora_utc,
    instagram: FonteDoInstagram | None = None,
) -> Handler:
    def gravar(
        rede: str,
        pagina: PaginaDeComentarios,
        conhecidos: set[str],
        momento: datetime,
        chave: str,
        adiante: list[str | None],
    ) -> tuple[int, bool]:
        """Grava o que é novo de uma página; devolve (quantos, se o trecho acaba aqui).

        Na mesma transação ficam pendentes a próxima página e os trechos de `adiante`, para a
        coleta retomar dali se o app fechar.
        """
        a_gravar, parar = _novos(pagina.conversas, conhecidos)
        parar = parar or not pagina.proxima
        gravados = 0
        with Session(engine) as session:
            for comentario in a_gravar:
                session.add(_linha(rede, comentario, momento))
                conhecidos.add(comentario.id_externo)
                gravados += 1
            proxima = None if parar else pagina.proxima
            _anotar_pendentes(session, chave, _a_retomar([proxima, *adiante]))
            session.commit()
        return gravados, parar

    def percorrer(
        rede: str,
        chave: str,
        buscar: Callable[[str | None], PaginaDeComentarios],
        conhecidos: set[str],
        momento: datetime,
        descartar_recusada: bool = False,
    ) -> int:
        """Lê o topo (novidades) e depois cada trecho pendente por falha anterior.

        `descartar_recusada`: abandona a pendência que a rede recusa de vez, para que uma URL
        inválida não trave a coleta dos demais vídeos.
        """
        with Session(engine) as session:
            trechos: list[str | None] = [None, *_ler_pendentes(session, chave)]
        total = 0
        for indice, inicio in enumerate(trechos):
            pagina_token = inicio
            while True:
                try:
                    pagina = buscar(pagina_token)
                except ErroDeComentarios:
                    if descartar_recusada and inicio is not None:
                        break
                    _guardar_falha(chave, pagina_token, trechos[indice + 1 :])
                    raise
                except Exception:
                    _guardar_falha(chave, pagina_token, trechos[indice + 1 :])
                    raise
                gravados, parar = gravar(
                    rede, pagina, conhecidos, momento, chave, trechos[indice + 1 :]
                )
                total += gravados
                if parar:
                    break
                pagina_token = pagina.proxima
        _gravar_pendentes(engine, chave, [])
        return total

    def _guardar_falha(chave: str, falhou: str | None, adiante: list[str | None]) -> None:
        _gravar_pendentes(engine, chave, _a_retomar([falhou, *adiante]))

    def coletar(ctx: JobContext) -> None:
        momento = agora()
        with Session(engine) as session:
            if _publicacao_pronta(session, momento):
                raise QuotaExceededError(
                    "publicação pronta na fila: coleta adiada (RN-20)",
                    momento + ADIAMENTO_POR_PUBLICACAO,
                )
            conhecidos_youtube = _ids_conhecidos(session, REDE_DOS_COMENTARIOS)
            conhecidos_instagram = _ids_conhecidos(session, REDE_INSTAGRAM)
        novos = {REDE_DOS_COMENTARIOS: 0, REDE_INSTAGRAM: 0}
        # A falha do YouTube só é propagada depois da coleta do Instagram (R7-4).
        falha_youtube: Exception | None = None
        tem_youtube = tem_instagram = False
        try:
            tem_youtube = coletar_youtube(ctx, novos, conhecidos_youtube, momento)
        except Exception as exc:
            falha_youtube = exc
        try:
            tem_instagram = coletar_instagram(novos, conhecidos_instagram, momento)
        except Exception:
            if falha_youtube is None:
                raise
            logger.exception("Instagram comment collection also failed")
        if falha_youtube is not None:
            raise falha_youtube
        resultado: dict[str, object] = {"novos": novos}
        if not tem_youtube and not tem_instagram:
            resultado[RESULTADO_SEM_CONTA] = True
        ctx.set_result(resultado)

    def coletar_youtube(
        ctx: JobContext, novos: dict[str, int], conhecidos: set[str], momento: datetime
    ) -> bool:
        """Devolve se havia canal conectado."""
        canal = canal_de()
        if canal is None:
            ctx.set_result({"novos": novos, "motivo": "sem canal do YouTube conectado"})
            return False
        conta_yt = _id_da_conta_conectada(engine, REDE_DOS_COMENTARIOS)
        token = token_de(conta_yt if conta_yt is not None else 0)
        chave = f"{CHAVE_PENDENTES_YOUTUBE}:{canal}"
        _migrar_pendentes_sem_canal(engine, chave)
        novos[REDE_DOS_COMENTARIOS] = percorrer(
            REDE_DOS_COMENTARIOS,
            chave,
            partial(coletor.pagina, token, canal),
            conhecidos,
            momento,
            descartar_recusada=True,
        )
        return True

    def coletar_instagram(novos: dict[str, int], conhecidos: set[str], momento: datetime) -> bool:
        """Devolve se havia conta conectada."""
        conta = None
        if instagram is not None:
            conta = instagram.conta_de()
            if conta is not None:
                conta_ig = _id_da_conta_conectada(engine, REDE_INSTAGRAM)
                token_ig = instagram.token_de(conta_ig if conta_ig is not None else 0)
                midias = instagram.coletor.videos(token_ig, conta)
                recusas: list[ErroDeComentarios] = []
                for media_id in midias:
                    # A recusa de uma mídia não impede as outras; quota e falha temporária sobem.
                    lidas: list[PaginaDeComentarios] = []
                    buscar = partial(instagram.coletor.pagina, token_ig, media_id)
                    try:
                        novos[REDE_INSTAGRAM] += percorrer(
                            REDE_INSTAGRAM,
                            f"{CHAVE_PENDENTES_INSTAGRAM}:{media_id}",
                            partial(_anotando, buscar, lidas),
                            conhecidos,
                            momento,
                            descartar_recusada=True,
                        )
                    except ErroDeComentarios as exc:
                        logger.warning(
                            "Instagram refused comments of media %s", media_id, exc_info=True
                        )
                        if not lidas:
                            recusas.append(exc)
                if midias and len(recusas) == len(midias):
                    raise ErroDeComentarios(
                        f"{MENSAGEM_INSTAGRAM_RECUSADO}: {recusas[-1]}"
                    ) from recusas[-1]
        return conta is not None

    return coletar

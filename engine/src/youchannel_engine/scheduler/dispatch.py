"""Despacho no horário (RF-15, RN-07).

- Redes com agendamento nativo comprovado (YouTube, `publishAt`): a publicação é enviada
  antecipadamente, até 24 h antes do horário. Se o horário já passou (computador desligado), vale
  a RN-07: até 2 h publica na hora; acima disso vai a `atrasado` (FC3-T11). No
  YouTube só com a visibilidade `public`: `publishAt` exige `private` no envio e o vídeo vira
  público no horário, então com `unlisted` ou `private` vale o despacho no horário, sem
  `publishAt` (FC2-T12).
- Demais redes: a publicação é enfileirada quando o horário chega. Atraso de até 2 h publica
  na hora e registra o atraso no payload do job; acima de 2 h não publica e vai a `atrasado`,
  à espera de "Publicar agora" ou "Remarcar" (RN-07).

Estados da publicação usados aqui: agendado, enfileirada, publicando, publicado, atrasado,
aguardando_quota, falhou, requer_acao (conta desconectada, D4-1). A EF só fixa `publicado` (RF-08).
"""

from __future__ import annotations

import hashlib
import json
import logging
from collections.abc import Callable, Mapping
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, cast

from sqlalchemy import Engine, case, func, or_, select, update
from sqlalchemy.orm import Session

from youchannel_engine import settings_store
from youchannel_engine.db.models import (
    Account,
    Derivative,
    Item,
    ItemMetadata,
    Job,
    Publication,
    PublicationAttempt,
)
from youchannel_engine.jobs.chain import (
    KIND_CORTAR_SILENCIOS,
    KIND_LEGENDAR,
    KIND_QUADROS,
    KIND_REENQUADRAR,
)
from youchannel_engine.jobs.cleanup import limpar_se_concluido
from youchannel_engine.jobs.errors import (
    QuotaExceededError,
    TemporaryJobError,
    TokenRecusadoError,
)
from youchannel_engine.jobs.queue import CANCELAVEIS, KIND_PRIORITARIO, JobQueue, JobState
from youchannel_engine.jobs.retry import MAX_RETRIES
from youchannel_engine.jobs.worker import Handler, JobContext
from youchannel_engine.pipeline.edit.etapas import DERIVADO_DA_ETAPA, derivado_final
from youchannel_engine.pipeline.thumbnails.escolha import imagem_escolhida
from youchannel_engine.publishers.base import (
    ComCapa,
    PedidoPublicacao,
    Privacidade,
    Publisher,
    Retomada,
)
from youchannel_engine.publishers.instagram import TokenRevogadoError
from youchannel_engine.publishers.tiktok import PublishIdDesconhecidoError
from youchannel_engine.publishers.youtube import PublisherRejectedError

_log = logging.getLogger(__name__)

AGENDADO = "agendado"
ENFILEIRADA = "enfileirada"
PUBLICANDO = "publicando"
PUBLICADO = "publicado"
ATRASADO = "atrasado"
AGUARDANDO_QUOTA = "aguardando_quota"
FALHOU = "falhou"
REQUER_ACAO = "requer_acao"

KIND_PUBLICAR = KIND_PRIORITARIO
# Resultado de cada tentativa de envio (RF-14). Mensagens de erro passam por limite de tamanho.
TENTATIVA_PUBLICADA = "publicado"
TENTATIVA_QUOTA = "aguardando_quota"
TENTATIVA_TEMPORARIA = "erro_temporario"
TENTATIVA_REJEITADA = "rejeitado"
TENTATIVA_ERRO = "erro"
MAX_MENSAGEM_DE_ERRO = 500
REDES_COM_AGENDAMENTO_NATIVO = frozenset({"youtube"})
JANELA_AGENDAMENTO_NATIVO = timedelta(hours=24)
TOLERANCIA_ATRASO = timedelta(hours=2)
ESPERA_DA_EDICAO = timedelta(minutes=1)
_KINDS_DE_EDICAO = (KIND_CORTAR_SILENCIOS, KIND_REENQUADRAR, KIND_LEGENDAR, KIND_QUADROS)
# Jobs que geram o vídeo enviado (quadros e capa não o alteram).
_KINDS_DO_VIDEO = (KIND_CORTAR_SILENCIOS, KIND_REENQUADRAR, KIND_LEGENDAR)
_ESTADOS_DE_EDICAO_PENDENTE = (
    JobState.NA_FILA,
    JobState.EM_EXECUCAO,
    JobState.AGUARDANDO_QUOTA,
    JobState.PAUSADO,
)
# `falhou` entra para que "Repetir" na Fila (job volta a `na_fila`) publique de novo (R2-A3).
_ESTADOS_PUBLICAVEIS = (AGENDADO, ENFILEIRADA, AGUARDANDO_QUOTA, FALHOU)


def _agendamento_nativo(engine: Engine, rede: str) -> bool:
    """Rede com agendamento nativo em uso: o YouTube só com visibilidade `public` (FC2-T12)."""
    if rede not in REDES_COM_AGENDAMENTO_NATIVO:
        return False
    if rede == "youtube":
        return settings_store.valor(engine, "youtube_visibility") == "public"
    return True


def _utc(momento: datetime) -> datetime:
    if momento.tzinfo is None:
        raise ValueError("horário sem fuso (RN-09: datas em UTC)")
    return momento


def esta_atrasada(agendada_para: datetime, agora: datetime) -> bool:
    """RN-07: atraso maior que 2 h exige decisão do usuário."""
    return _utc(agora) - _utc(agendada_para) > TOLERANCIA_ATRASO


def enfileira_vencidas(engine: Engine, queue: JobQueue, agora: datetime) -> list[int]:
    """Enfileira as publicações no horário (ou antecipadas, para redes nativas). Devolve os IDs."""
    _utc(agora)
    enfileiradas: list[int] = []
    with Session(engine) as session:
        candidatas = session.scalars(
            select(Publication).where(
                Publication.state == AGENDADO, Publication.scheduled_for.is_not(None)
            )
        ).all()
        for publicacao in candidatas:
            assert publicacao.scheduled_for is not None
            horario = _utc(publicacao.scheduled_for)
            nativo = _agendamento_nativo(engine, publicacao.network)
            if nativo and horario > agora + JANELA_AGENDAMENTO_NATIVO:
                continue
            if not nativo and horario > agora:
                continue
            if (
                publicacao.external_id is None
                and horario <= agora
                and esta_atrasada(horario, agora)
            ):
                # RN-07 vale também para o nativo: o envio antecipado não aconteceu (FC3-T11).
                # Com o ID da rede o envio aconteceu: enfileira para o handler concluir (R12-1).
                _transita_se_igual(session, publicacao, horario, ATRASADO)
                session.commit()
                continue
            atraso_s = max(0, int((agora - horario).total_seconds()))
            # Enfileira antes de marcar: se o processo cair entre os dois passos, o handler
            # aceita o job duplicado sem publicar de novo (a transição é condicional).
            job_id = queue.enqueue(
                publicacao.item_id,
                KIND_PUBLICAR,
                {"publication_id": publicacao.id, "atraso_s": atraso_s},
                now=agora,
            )
            gravou = _transita_se_igual(session, publicacao, horario, ENFILEIRADA)
            session.commit()  # solta o bloqueio de escrita antes do próximo enqueue/cancel
            if gravou:
                enfileiradas.append(publicacao.id)
            else:
                # O usuário reagendou entre a leitura e a gravação: o reagendamento prevalece.
                queue.cancel(job_id, now=agora)
    return enfileiradas


def _transita_se_igual(
    session: Session, publicacao: Publication, horario: datetime, para: str
) -> bool:
    """UPDATE condicional (FC2-T08): só grava se estado e horário lidos continuam os mesmos.

    Devolve False quando o usuário reagendou ou cancelou no meio do tique.

    Transição automática não grava `updated_at`, que marca a edição do usuário (RN-19, R15-01).
    """
    resultado = session.execute(
        update(Publication)
        .where(
            Publication.id == publicacao.id,
            Publication.state == AGENDADO,
            Publication.scheduled_for == horario,
        )
        .values(state=para)
    )
    return int(cast(Any, resultado).rowcount) == 1


def publicar_agora(engine: Engine, publicacao_id: int, agora: datetime) -> None:
    """RN-07, opção "Publicar agora" para publicação atrasada."""
    _reagenda(engine, publicacao_id, agora, agora)


def remarcar(engine: Engine, publicacao_id: int, novo_horario: datetime, agora: datetime) -> None:
    """RN-07, opção "Remarcar" (o próximo pico vem da F3-3-T01)."""
    _reagenda(engine, publicacao_id, _utc(novo_horario), agora)


def _reagenda(engine: Engine, publicacao_id: int, horario: datetime, agora: datetime) -> None:
    with Session(engine) as session:
        publicacao = session.get(Publication, publicacao_id)
        if publicacao is None:
            raise LookupError(f"publicação {publicacao_id} não existe")
        if publicacao.state != ATRASADO:
            raise ValueError("só publicação atrasada pode ser publicada agora ou remarcada")
        publicacao.state = AGENDADO
        publicacao.scheduled_for = horario
        publicacao.updated_at = agora
        session.commit()


# Redes cujo envio confere a sessão (ou contêiner) antiga antes de criar outra (R7-1, R8-2).
REDES_COM_SESSAO_ANTERIOR = ("youtube", "instagram", "tiktok")


def valores_da_sessao_ao_reagendar(rede: str) -> dict[str, Any]:
    """O que o reagendamento faz com a sessão de upload guardada, sem duplicar o vídeo (R7-1).

    A rede pode ter aceitado o envio e a resposta final ter se perdido. No YouTube a sessão leva
    o `publishAt` antigo (R4-B4): sai de `upload_url`, mas fica guardada para o envio conferir se
    ela já virou vídeo antes de abrir outra. No Instagram o contêiner não leva horário: fica.
    """
    if rede != "youtube":
        return {}
    return {
        "upload_url": None,
        "previous_upload_url": func.coalesce(
            Publication.upload_url, Publication.previous_upload_url
        ),
    }


class JobEmExecucaoError(Exception):
    """A publicação tem um job `publicar` em execução; não dá para tirá-lo da fila."""


def cancela_jobs_pendentes(session: Session, publicacao_id: int) -> int:
    """Cancela os jobs `publicar` da publicação que ainda não começaram (fila, quota, pausa).

    Ao reagendar, o job antigo (por exemplo o de quota, com `next_run_at` no horário velho)
    não pode publicar antes do novo horário. Job em execução não é cancelado: levanta
    `JobEmExecucaoError`. Cada job só é cancelado se continua no estado lido; se o worker o
    reservou no meio, levanta o mesmo erro (R6-1). Quem chama confirma a transação.
    """
    jobs = [
        job
        for job in session.scalars(select(Job).where(Job.kind == KIND_PUBLICAR)).all()
        if (job.payload or {}).get("publication_id") == publicacao_id
    ]
    if any(job.state == JobState.EM_EXECUCAO for job in jobs):
        raise JobEmExecucaoError(f"publicação {publicacao_id} tem job em execução")
    agora = datetime.now(UTC)
    cancelados = 0
    for job in jobs:
        if job.state not in CANCELAVEIS:
            continue
        resultado = session.execute(
            update(Job)
            .where(Job.id == job.id, Job.state == job.state)
            .values(state=JobState.CANCELADO, next_run_at=None, updated_at=agora)
        )
        if int(cast(Any, resultado).rowcount) == 1:
            cancelados += 1
        elif session.scalar(select(Job.state).where(Job.id == job.id)) == JobState.EM_EXECUCAO:
            raise JobEmExecucaoError(f"publicação {publicacao_id} tem job em execução")
    return cancelados


def _limpeza_apos_publicar(engine: Engine, item_id: int) -> None:
    """RF-21: a limpeza roda depois da confirmação. Falha nela não pode refazer a publicação."""
    try:
        limpar_se_concluido(engine, item_id)
    except Exception:
        _log.exception("limpeza do item %s falhou depois da publicação", item_id)


def _envia_capa(
    engine: Engine, adaptador: Publisher, token: str, item_id: int, video_id: str
) -> None:
    """RF-20: envia a capa escolhida, se a rede aceita. O vídeo já está na rede, então a falha
    só vira aviso: não muda o estado da publicação nem refaz o envio.
    """
    if not isinstance(adaptador, ComCapa):
        return
    try:
        with Session(engine) as session:
            imagem = imagem_escolhida(session, item_id)
        if imagem is not None:
            adaptador.definir_capa(token, video_id, imagem)
    except Exception:
        _log.warning("thumbnail not sent for item %s (video %s)", item_id, video_id, exc_info=True)


def _antes_do_horario(engine: Engine, publicacao_id: int) -> bool:
    """Publicação ainda `agendado` cujo horário não chegou (nem está na janela nativa) (R3-A1).

    O despacho normal marca `enfileirada` antes de o job rodar; um job que encontra a publicação
    em `agendado` com horário futuro é um job antigo e não pode enviar.
    """
    with Session(engine) as session:
        publicacao = session.get(Publication, publicacao_id)
        if publicacao is None or publicacao.state != AGENDADO or publicacao.scheduled_for is None:
            return False
        horario = _utc(publicacao.scheduled_for)
        agora = datetime.now(UTC)
        if _agendamento_nativo(engine, publicacao.network):
            return horario > agora + JANELA_AGENDAMENTO_NATIVO
        return horario > agora


def _atrasada_alem_da_tolerancia(engine: Engine, publicacao_id: int, ctx: JobContext) -> bool:
    """RN-07 em toda rede: horário vencido há mais de 2 h vai a `atrasado` (FC3-T11, FC4-T01).

    Vale com ou sem agendamento nativo e também para a publicação esperando quota ou repetindo
    depois de falha: publicar agora sairia fora da tolerância; o usuário decide entre "Publicar
    agora" e "Remarcar".

    Com `external_id` a rede já recebeu o vídeo: em nenhum estado vai a `atrasado`; o handler
    consulta a rede e conclui (R11-2). Se a rede recusar o envio, o ID é apagado e o reenvio
    volta a seguir a RN-07.

    `publicando` entra quando é resto de uma queda (sem outro job vivo). A sessão guardada não é
    confirmação (o envio pode estar pela metade) e fica na publicação para o reenvio conferir
    antes de criar outra (R10-15).
    """
    with Session(engine) as session:
        publicacao = session.get(Publication, publicacao_id)
        if publicacao is None or publicacao.external_id is not None:
            return False
        if publicacao.state not in _ESTADOS_PUBLICAVEIS and not (
            _retomavel_apos_queda(engine, publicacao_id, ctx)
        ):
            return False
        if publicacao.scheduled_for is None:
            return False
        if not esta_atrasada(publicacao.scheduled_for, datetime.now(UTC)):
            return False
        estado = publicacao.state
    return _marca(engine, publicacao_id, (estado,), ATRASADO) > 0


def _devolve_envio_antecipado(engine: Engine, publicacao_id: int) -> bool:
    """Envio antecipado enfileirado cujo agendamento nativo deixou de valer volta a `agendado`.

    Sem agendamento nativo (visibilidade não-pública no YouTube) e com o horário no futuro, o
    envio sairia antes da hora; o despacho normal publica no horário (FC3-T09, R3-B4).
    """
    with Session(engine) as session:
        publicacao = session.get(Publication, publicacao_id)
        if publicacao is None or publicacao.state != ENFILEIRADA:
            return False
        if publicacao.scheduled_for is None:
            return False
        if _utc(publicacao.scheduled_for) <= datetime.now(UTC):
            return False
        if _agendamento_nativo(engine, publicacao.network):
            return False
    return _marca(engine, publicacao_id, (ENFILEIRADA,), AGENDADO) > 0


def _conta_desconectada(engine: Engine, publicacao_id: int) -> bool:
    with Session(engine) as session:
        publicacao = session.get(Publication, publicacao_id)
        conta = session.get(Account, publicacao.account_id) if publicacao is not None else None
        # `requer_acao`: o token foi revogado ou expirou sem renovação (R5-B5).
        return conta is not None and conta.state in ("desconectada", "requer_acao")


def marca_requer_acao_da_conta(session: Session, conta_id: int) -> list[int]:
    """Conta desconectada: publicações ainda não enviadas vão a `requer_acao` (D4-1, EF RF-16).

    Cancela os jobs pendentes de cada uma (job em execução fica: o handler confere a conta).
    Devolve os IDs marcados. Quem chama confirma a transação.

    Não grava `updated_at`: a marcação é do sistema, não uma edição do usuário (RN-19, R15-01).
    """
    marcadas: list[int] = []
    publicacoes = session.scalars(
        select(Publication).where(
            Publication.account_id == conta_id,
            Publication.state.in_((AGENDADO, ENFILEIRADA, AGUARDANDO_QUOTA, ATRASADO)),
        )
    ).all()
    for publicacao in publicacoes:
        publicacao_id, estado_lido = publicacao.id, publicacao.state
        # UPDATE condicionado ao estado lido (R6-1), antes de cancelar os jobs: se o worker ou o
        # tique mudou a publicação no meio, nada muda nela nem na fila.
        gravou = session.execute(
            update(Publication)
            .where(Publication.id == publicacao_id, Publication.state == estado_lido)
            .values(state=REQUER_ACAO)
        )
        if int(cast(Any, gravou).rowcount) != 1:
            continue
        try:
            cancela_jobs_pendentes(session, publicacao_id)
        except JobEmExecucaoError:
            session.execute(
                update(Publication).where(Publication.id == publicacao_id).values(state=estado_lido)
            )
            continue
        marcadas.append(publicacao_id)
    return marcadas


def conta_requer_acao(engine: Engine, conta_id: int) -> None:
    """A rede recusou o token de vez: a conta e as publicações pendentes pedem ação (FL-01)."""
    with Session(engine) as session:
        session.execute(
            update(Account)
            .where(Account.id == conta_id, Account.state == "conectada")
            .values(state=REQUER_ACAO)
        )
        marca_requer_acao_da_conta(session, conta_id)
        session.commit()


def _item_da_publicacao(engine: Engine, publicacao_id: int) -> int | None:
    with Session(engine) as session:
        return session.scalar(select(Publication.item_id).where(Publication.id == publicacao_id))


def _edicao_pendente(engine: Engine, item_id: int) -> bool:
    """Há job de edição do item pendente: os derivados podem estar pela metade (R3-A5)."""
    with Session(engine) as session:
        return (
            session.scalars(
                select(Job.id).where(
                    Job.item_id == item_id,
                    Job.kind.in_(_KINDS_DE_EDICAO),
                    Job.state.in_(_ESTADOS_DE_EDICAO_PENDENTE),
                )
            ).first()
            is not None
        )


def _edicao_incompleta(engine: Engine, item_id: int) -> bool:
    """O último job de edição do vídeo falhou ou foi cancelado (R7-2).

    Os derivados que restam são de uma cadeia anterior e não correspondem às etapas atuais.
    """
    with Session(engine) as session:
        ultimo = session.scalars(
            select(Job.state)
            .where(Job.item_id == item_id, Job.kind.in_(_KINDS_DO_VIDEO))
            .order_by(Job.id.desc())
            .limit(1)
        ).first()
    return ultimo in (JobState.FALHOU, JobState.CANCELADO)


def _falha_e_esquece_o_envio(engine: Engine, publicacao_id: int) -> None:
    """R9-3: `falhou` e, no mesmo UPDATE, sem o ID recusado, inclusive a marca anterior (R11-3).

    Nada reenvia sozinho; o "Repetir" do usuário, depois de conferir na rede, faz um envio novo.
    """
    with Session(engine) as session:
        session.execute(
            update(Publication)
            .where(Publication.id == publicacao_id, Publication.state == PUBLICANDO)
            .values(state=FALHOU, upload_url=None, previous_upload_url=None, external_id=None)
        )
        session.commit()


def _marca(engine: Engine, publicacao_id: int, de: tuple[str, ...], para: str) -> int:
    """Transição condicional: só muda se o estado atual estiver em `de`. Devolve linhas afetadas."""
    with Session(engine) as session:
        resultado = session.execute(
            update(Publication)
            .where(Publication.id == publicacao_id, Publication.state.in_(de))
            .values(state=para)
        )
        session.commit()
    return int(cast(Any, resultado).rowcount)


def _impressao_do_texto(rede: str, pedido: PedidoPublicacao) -> str | None:
    """Impressão do texto que a rede recebe ao abrir a sessão (R12-36).

    None nas redes que mandam o texto depois do upload: não ficam com texto antigo.
    """
    if rede not in REDES_COM_SESSAO_ANTERIOR:
        return None
    texto = [pedido.descricao]
    if rede == "youtube":  # só ele recebe título e tags
        texto += [pedido.titulo, *pedido.tags]
    return hashlib.sha256(json.dumps(texto).encode("utf-8")).hexdigest()


def _inicia_envio(engine: Engine, publicacao_id: int) -> bool:
    """Marca `publicando` só se o horário ainda vale, no mesmo UPDATE condicional (R6-2).

    Um reagendamento pode cair entre as checagens do handler e esta transição. Com o horário
    novo no futuro (além da janela nativa), não envia: a publicação volta a `agendado` e o
    despacho a enfileira na hora certa, sem gastar tentativa.
    """
    with Session(engine) as session:
        rede = session.scalar(select(Publication.network).where(Publication.id == publicacao_id))
        if rede is None:
            return False
        limite = datetime.now(UTC)
        if _agendamento_nativo(engine, rede):
            limite += JANELA_AGENDAMENTO_NATIVO
        resultado = session.execute(
            update(Publication)
            .where(
                Publication.id == publicacao_id,
                Publication.state.in_(_ESTADOS_PUBLICAVEIS),
                or_(Publication.scheduled_for.is_(None), Publication.scheduled_for <= limite),
            )
            .values(state=PUBLICANDO)
        )
        iniciou = int(cast(Any, resultado).rowcount) == 1
        if not iniciou:
            session.execute(
                update(Publication)
                .where(
                    Publication.id == publicacao_id,
                    Publication.state.in_((ENFILEIRADA, AGUARDANDO_QUOTA)),
                    Publication.scheduled_for > limite,
                )
                .values(state=AGENDADO)
            )
        session.commit()
    return iniciou


def _registra_tentativa(
    engine: Engine,
    publicacao_id: int,
    inicio: datetime,
    resultado: str,
    codigo: str | None = None,
    mensagem: str | None = None,
) -> None:
    """RF-14: uma linha por tentativa de envio, com o erro da rede quando houver."""
    with Session(engine) as session:
        session.add(
            PublicationAttempt(
                publication_id=publicacao_id,
                started_at=inicio,
                finished_at=datetime.now(UTC),
                result=resultado,
                error_code=codigo,
                error_message=mensagem[:MAX_MENSAGEM_DE_ERRO] if mensagem else None,
            )
        )
        session.commit()


def _retomavel_apos_queda(engine: Engine, publicacao_id: int, ctx: JobContext) -> bool:
    """RF-27, RNF-09: `publicando` sem outro job vivo é resto de uma queda; o envio continua.

    O job recuperado por `recover_interrupted` chega com a publicação ainda `publicando`. Se
    outro job da mesma publicação está em execução, quem publica é ele (RN-11).
    """
    with Session(engine) as session:
        estado = session.scalar(select(Publication.state).where(Publication.id == publicacao_id))
        if estado != PUBLICANDO:
            return False
        outros = session.scalars(
            select(Job).where(
                Job.kind == KIND_PUBLICAR,
                Job.state == JobState.EM_EXECUCAO,
                Job.id != ctx.job_id,
            )
        ).all()
        return not any((job.payload or {}).get("publication_id") == publicacao_id for job in outros)


def criar_handler_publicacao(
    engine: Engine,
    publicadores: Mapping[str, Publisher],
    token_de: Callable[[int], str],
    privacidade: Privacidade = "private",
    recusa_token: Callable[[int, str], None] | None = None,
) -> Handler:
    """Job `publicar`: envia a publicação pelo adaptador da rede (RF-08, RN-11).

    `token_de` entrega o access token da conta da publicação a cada chamada (vem do main, RN-08).
    `privacidade` é `private` por padrão: a publicação real só vai ao público por escolha do
    usuário (EF, RN do checklist de aprovações). No YouTube vale a visibilidade configurada
    (`youtube_visibility`), lida a cada envio e a mesma no envio imediato e no agendado (R2-A8).
    `recusa_token` avisa que a rede recusou o token, para o main renová-lo (R17-03).
    """

    def publicar(ctx: JobContext) -> None:
        payload = ctx.payload or {}
        publicacao_id = int(payload["publication_id"])
        if _antes_do_horario(engine, publicacao_id):
            _log.info("publication %s still scheduled for later; job skipped", publicacao_id)
            return  # job antigo reenfileirado ("Repetir") após reagendar: não antecipa (R3-A1)
        if _conta_desconectada(engine, publicacao_id):
            # Conta desconectada: não publica com token que ficou em memória (D4-1).
            # `publicando` entra só se for resto de queda (sem outro job vivo) (R5-B1).
            de: tuple[str, ...] = _ESTADOS_PUBLICAVEIS
            if _retomavel_apos_queda(engine, publicacao_id, ctx):
                de = (*de, PUBLICANDO)
            _marca(engine, publicacao_id, de, REQUER_ACAO)
            _log.info("publication %s: account disconnected; action required", publicacao_id)
            return
        if _atrasada_alem_da_tolerancia(engine, publicacao_id, ctx):
            _log.info("publication %s is late beyond tolerance; marked late (RN-07)", publicacao_id)
            return
        if _devolve_envio_antecipado(engine, publicacao_id):
            _log.info("publication %s back to scheduled; no native scheduling", publicacao_id)
            return
        item_da_publicacao = _item_da_publicacao(engine, publicacao_id)
        if item_da_publicacao is not None and _edicao_pendente(engine, item_da_publicacao):
            # Etapas alteradas depois do agendamento: a edição ainda refaz os derivados. Não envia
            # o parcial; o job espera sem gastar tentativa e a publicação segue como está (R3-A5).
            _log.info(
                "item %s still being edited; publication %s deferred",
                item_da_publicacao,
                publicacao_id,
            )
            raise QuotaExceededError(
                "edição do vídeo em andamento", retry_at=datetime.now(UTC) + ESPERA_DA_EDICAO
            )
        if item_da_publicacao is not None and _edicao_incompleta(engine, item_da_publicacao):
            de = _ESTADOS_PUBLICAVEIS
            if _retomavel_apos_queda(engine, publicacao_id, ctx):
                de = (*de, PUBLICANDO)
            if not _marca(engine, publicacao_id, de, FALHOU):
                return  # já publicada ou em andamento (RN-11)
            mensagem = "a edição do vídeo não terminou; repita a edição na Fila antes de publicar"
            _registra_tentativa(
                engine,
                publicacao_id,
                datetime.now(UTC),
                TENTATIVA_ERRO,
                "edicao_incompleta",
                mensagem,
            )
            raise ValueError(mensagem)
        if not _inicia_envio(engine, publicacao_id) and not (
            _retomavel_apos_queda(engine, publicacao_id, ctx)
        ):
            return  # já publicada, em andamento, atrasada ou reagendada: nada a fazer (RN-11)
        with Session(engine) as session:
            publicacao = session.get(Publication, publicacao_id)
            if publicacao is None:
                raise LookupError(f"publicação {publicacao_id} não existe")
            rede = publicacao.network
            conta_id = publicacao.account_id
            derivado = (
                session.get(Derivative, publicacao.derivative_id)
                if publicacao.derivative_id
                else None
            )
            meta = (
                session.get(ItemMetadata, publicacao.metadata_id)
                if publicacao.metadata_id
                else None
            )
            # Sem derivado, a publicação envia o bruto (F4-T06: nenhuma etapa de edição ligada).
            item = session.get(Item, publicacao.item_id)
            item_id = publicacao.item_id
            if item is None or meta is None:
                _marca(engine, publicacao_id, (PUBLICANDO,), FALHOU)
                raise ValueError("publicação sem item ou metadados")
            arquivo = Path(derivado.path) if derivado is not None else Path(item.source_path)
            if derivado is None or derivado.kind in DERIVADO_DA_ETAPA.values():
                # O derivado guardado na publicação pode ter sido refeito ou desligado na Revisão
                # (RF-22): envia o final de agora, ou o bruto se nenhuma etapa está ativa.
                final = derivado_final(engine, publicacao.item_id)
                arquivo = Path(final.path) if final is not None else Path(item.source_path)
            pedido = PedidoPublicacao(
                titulo=meta.title,
                descricao=" ".join([meta.description, *meta.hashtags]).strip(),
                tags=tuple(meta.tags),
                privacidade=(
                    cast(Privacidade, settings_store.valor(engine, "youtube_visibility"))
                    if rede == "youtube"
                    else privacidade
                ),
            )
            agendada = publicacao.scheduled_for
            sessao = publicacao.upload_url
            sessao_anterior = publicacao.previous_upload_url
            tamanho_sessao = publicacao.upload_size
            video = publicacao.external_id
            # R11-1: a sessão leva a visibilidade (e o `publishAt`) de quando foi aberta. Se ela
            # mudou (ou não se sabe qual era), não se retoma: só se confere se já virou vídeo.
            if rede == "youtube" and publicacao.upload_visibility != pedido.privacidade:
                sessao, sessao_anterior = None, sessao or sessao_anterior

        adaptador = publicadores.get(rede)
        if adaptador is None:
            _marca(engine, publicacao_id, (PUBLICANDO,), FALHOU)
            raise ValueError(f"sem adaptador para a rede {rede}")
        ctx.report_progress(10)
        impressao = _impressao_do_texto(rede, pedido)

        def guarda_sessao(url: str) -> None:
            tamanho = arquivo.stat().st_size if arquivo.is_file() else None
            publico = rede == "youtube" and pedido.privacidade == "public"
            with Session(engine) as session:
                session.execute(
                    update(Publication)
                    .where(Publication.id == publicacao_id)
                    .values(
                        upload_url=url,
                        previous_upload_url=None,
                        upload_size=tamanho,
                        upload_public_at=agendada if publico else None,
                        upload_visibility=pedido.privacidade if rede == "youtube" else None,
                        upload_text_hash=impressao,
                    )
                )
                session.commit()

        def guarda_video(video_id: str) -> None:
            with Session(engine) as session:
                session.execute(
                    update(Publication)
                    .where(Publication.id == publicacao_id)
                    .values(external_id=video_id)
                )
                session.commit()

        def descarta_video() -> None:
            with Session(engine) as session:
                session.execute(
                    update(Publication)
                    .where(Publication.id == publicacao_id)
                    .values(external_id=None)
                )
                session.commit()

        retomada = Retomada(
            sessao=sessao,
            sessao_anterior=sessao_anterior,
            tamanho_sessao=tamanho_sessao,
            video_id=video,
            ao_criar_sessao=guarda_sessao,
            ao_receber_video=guarda_video,
            ao_descartar_video=descarta_video,
        )
        agora = datetime.now(UTC)
        try:
            token = token_de(conta_id)
        except TemporaryJobError as erro:
            _registra_tentativa(
                engine, publicacao_id, agora, TENTATIVA_TEMPORARIA, "sem_token", str(erro)
            )
            # Sem token (ainda não entregue pelo main ou expirado): volta à fila para tentar
            # depois; na última tentativa (o worker falha o job) é falha definitiva (RN-06, RF-16).
            esgotada = ctx.attempts + 1 > MAX_RETRIES
            _marca(engine, publicacao_id, (PUBLICANDO,), FALHOU if esgotada else ENFILEIRADA)
            raise
        except Exception as erro:
            _registra_tentativa(
                engine, publicacao_id, agora, TENTATIVA_ERRO, type(erro).__name__, str(erro)
            )
            _marca(engine, publicacao_id, (PUBLICANDO,), FALHOU)
            raise
        try:
            if (
                agendada is not None
                and _utc(agendada) > agora
                and _agendamento_nativo(engine, rede)
            ):
                resultado = adaptador.schedule(token, pedido, arquivo, agendada, retomada)
            else:
                resultado = adaptador.upload(token, pedido, arquivo, retomada)
        except QuotaExceededError as erro:
            _registra_tentativa(engine, publicacao_id, agora, TENTATIVA_QUOTA, "quota", str(erro))
            _marca(engine, publicacao_id, (PUBLICANDO,), AGUARDANDO_QUOTA)
            raise
        except TokenRevogadoError as erro:
            # FL-01 (R15-04): sem renovação, repetir não resolve; o usuário precisa reconectar.
            _registra_tentativa(
                engine, publicacao_id, agora, TENTATIVA_REJEITADA, "token_revogado", str(erro)
            )
            _marca(engine, publicacao_id, (PUBLICANDO,), REQUER_ACAO)
            conta_requer_acao(engine, conta_id)
            raise PublisherRejectedError(str(erro)) from erro
        except TemporaryJobError as erro:
            codigo = "temporario"
            if isinstance(erro, TokenRecusadoError):
                codigo = "token_recusado"
                if recusa_token is not None:
                    recusa_token(conta_id, token)
            _registra_tentativa(
                engine, publicacao_id, agora, TENTATIVA_TEMPORARIA, codigo, str(erro)
            )
            # Última tentativa (o worker conta esta e falha o job): falha definitiva (RN-06, RF-16).
            esgotada = ctx.attempts + 1 > MAX_RETRIES
            _marca(engine, publicacao_id, (PUBLICANDO,), FALHOU if esgotada else ENFILEIRADA)
            raise
        except PublishIdDesconhecidoError as erro:
            _registra_tentativa(
                engine,
                publicacao_id,
                agora,
                TENTATIVA_REJEITADA,
                "publish_id_desconhecido",
                str(erro),
            )
            _falha_e_esquece_o_envio(engine, publicacao_id)
            raise
        except PublisherRejectedError as erro:
            _registra_tentativa(
                engine, publicacao_id, agora, TENTATIVA_REJEITADA, "rejeitado", str(erro)
            )
            _marca(engine, publicacao_id, (PUBLICANDO,), FALHOU)
            raise
        except Exception as erro:
            # Outro erro: o worker falha o job sem retentativa, então a publicação também falha.
            _registra_tentativa(
                engine, publicacao_id, agora, TENTATIVA_ERRO, type(erro).__name__, str(erro)
            )
            _marca(engine, publicacao_id, (PUBLICANDO,), FALHOU)
            raise

        _registra_tentativa(engine, publicacao_id, agora, TENTATIVA_PUBLICADA)
        # Antes da limpeza, que apaga as imagens; antes de `publicado`, para uma queda aqui
        # repetir o envio da capa junto com a confirmação (o vídeo não é reenviado, RN-11).
        _envia_capa(engine, adaptador, token, item_id, resultado.external_id)
        with Session(engine) as session:
            session.execute(
                update(Publication)
                .where(Publication.id == publicacao_id)
                .values(
                    state=PUBLICADO,
                    external_id=resultado.external_id,
                    # R12-4: sessão nova grava a visibilidade atual; diferença indica vídeo
                    # recuperado de sessão antiga, que ficou com a visibilidade dela.
                    stale_visibility=case(
                        (
                            Publication.upload_visibility != pedido.privacidade,
                            Publication.upload_visibility,
                        ),
                        else_=None,
                    ),
                    # R12-36: mesma ideia para o texto (nulo se a sessão não o registrou).
                    stale_text=case((Publication.upload_text_hash != impressao, True), else_=None),
                )
            )
            session.commit()
        _limpeza_apos_publicar(engine, item_id)
        ctx.set_result({"publication_id": publicacao_id, "external_id": resultado.external_id})

    return publicar

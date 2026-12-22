"""Regras da revisão de um item: editar metadados, aprovar e descartar (RF-05, RN-03, RN-04).

A aprovação só grava a decisão e o horário escolhido; quem chama cria as publicações
(rota de aprovar na Revisão e modo automático, via `pipeline.automatico`).
"""

from __future__ import annotations

import hashlib
import json
import logging
from datetime import UTC, datetime
from typing import Any, cast

from sqlalchemy import Engine, select, update
from sqlalchemy.orm import Session

from youchannel_engine.db.models import Item, ItemMetadata, Job, Publication
from youchannel_engine.jobs.cleanup import limpar_se_concluido
from youchannel_engine.jobs.queue import JobState
from youchannel_engine.pipeline.metadata.limits import adjust_to_limits
from youchannel_engine.pipeline.metadata.types import NETWORKS, Network, NetworkMetadata
from youchannel_engine.scheduler.dispatch import (
    KIND_PUBLICAR,
    JobEmExecucaoError,
    cancela_jobs_pendentes,
)

ITEM_PARA_REVISAR = "transcrito"
ITEM_APROVADO = "aprovado"
HORARIO_JA_PASSOU = "o horário escolhido já passou"
ITEM_DESCARTADO = "descartado"

_log = logging.getLogger(__name__)


class AcaoInvalidaError(Exception):
    """A ação não vale no estado atual do item (vira 409)."""


class DadosInvalidosError(ValueError):
    """Os dados enviados não passam nas regras (vira 422)."""


_PUBLICACAO_CANCELAVEL = frozenset(
    {"agendado", "enfileirada", "aguardando_quota", "atrasado", "falhou", "requer_acao"}
)


def _item(session: Session, item_id: int) -> Item:
    item = session.get(Item, item_id)
    if item is None:
        raise LookupError(f"item {item_id} não existe")
    return item


def edita_metadados(
    session: Session, item_id: int, rede: str, novo: NetworkMetadata
) -> ItemMetadata:
    """Troca os metadados de uma rede. Recusa o que passa do limite da rede (RN-04).

    Sem geração (LLM em falha), cria a linha da rede da regra com o texto escrito à mão (FL-01).
    """
    if rede not in NETWORKS:
        raise LookupError(f"rede desconhecida: {rede}")
    trava_o_item(session, item_id)
    item = _item(session, item_id)
    if item.state != ITEM_PARA_REVISAR:
        raise AcaoInvalidaError(f"item está em '{item.state}'; só se edita antes de aprovar")
    linha = session.scalars(
        select(ItemMetadata).where(ItemMetadata.item_id == item_id, ItemMetadata.network == rede)
    ).first()
    if linha is None and rede not in _redes_da_regra(session):
        raise LookupError(f"item {item_id} não tem metadados para {rede}")
    ajuste = adjust_to_limits(rede_valida(rede), novo)
    if ajuste.adjusted:
        raise DadosInvalidosError("; ".join(ajuste.adjustments))
    if linha is None:
        linha = ItemMetadata(item_id=item_id, network=rede)
        session.add(linha)
    linha.title = novo.title
    linha.description = novo.description
    linha.hashtags = novo.hashtags
    linha.tags = novo.tags
    linha.adjusted = False
    linha.manual = True
    session.commit()
    return linha


def trava_o_item(session: Session, item_id: int) -> None:
    """Toma a trava de escrita antes de ler os metadados do item (R12-43).

    A edição à mão e o fim do job `metadados` não se cruzam: um lê o que o outro já gravou.
    """
    session.execute(update(Item).where(Item.id == item_id).values(state=Item.state))


def _redes_da_regra(session: Session) -> tuple[str, ...]:
    # Import local: `pipeline.automatico` importa este módulo.
    from youchannel_engine.pipeline.automatico import regra_ativa

    return regra_ativa(session).redes


def redes_sem_metadados(session: Session, item_id: int) -> list[str]:
    """Redes da regra ainda sem texto para o item, na ordem da regra."""
    com_texto = set(
        session.scalars(select(ItemMetadata.network).where(ItemMetadata.item_id == item_id))
    )
    return [rede for rede in _redes_da_regra(session) if rede not in com_texto]


def rede_valida(rede: str) -> Network:
    if rede not in NETWORKS:
        raise LookupError(f"rede desconhecida: {rede}")
    return cast(Network, rede)


def impressao_do_texto(linha: ItemMetadata) -> str:
    """Impressão do texto de uma rede, para a aprovação conferir o que a tela mostrava (R12-48)."""
    texto = [linha.title, linha.description, linha.hashtags, linha.tags]
    return hashlib.sha256(json.dumps(texto).encode("utf-8")).hexdigest()


def _redes_com_texto_mudado(session: Session, item_id: int, vistas: dict[str, str]) -> list[str]:
    """Redes da regra cujo texto atual não é o que a tela mostrava, na ordem da regra."""
    atuais = {
        linha.network: impressao_do_texto(linha)
        for linha in session.scalars(select(ItemMetadata).where(ItemMetadata.item_id == item_id))
    }
    return [rede for rede in _redes_da_regra(session) if atuais.get(rede) != vistas.get(rede)]


def aprova(
    session: Session,
    item_id: int,
    agendar_para: datetime,
    agora: datetime | None = None,
    impressoes: dict[str, str] | None = None,
) -> Item:
    """Aprova o item com o horário escolhido. Sem aprovação, nada é agendado (RN-03).

    Só aprova com texto em todas as redes da regra: não se agenda parte dela (R12-43).

    Com `impressoes` (rede -> impressão do texto na tela), recusa o texto que mudou (R12-48).

    Não confirma a transação: quem chama a confirma junto com as publicações (R10-7).
    """
    if impressoes is not None:
        # Trava antes de ler: o texto conferido é o mesmo que se agenda nesta transação.
        trava_o_item(session, item_id)
    momento = datetime.now(UTC) if agora is None else agora
    item = _item(session, item_id)
    if item.state != ITEM_PARA_REVISAR:
        raise AcaoInvalidaError(f"item está em '{item.state}'; só se aprova um item em revisão")
    sem_texto = redes_sem_metadados(session, item_id)
    if sem_texto:
        raise AcaoInvalidaError(f"item sem metadados para: {', '.join(sem_texto)}")
    if impressoes is not None:
        mudadas = _redes_com_texto_mudado(session, item_id, impressoes)
        if mudadas:
            raise AcaoInvalidaError(f"o texto mudou desde a tela em: {', '.join(mudadas)}")
    if agendar_para <= momento:
        raise DadosInvalidosError(HORARIO_JA_PASSOU)
    # UPDATE condicionado (R10-7): de duas aprovações simultâneas, só uma passa.
    resultado = session.execute(
        update(Item)
        .where(Item.id == item_id, Item.state == ITEM_PARA_REVISAR)
        .values(
            state=ITEM_APROVADO, approved_at=momento, scheduled_for=agendar_para.astimezone(UTC)
        )
    )
    if int(cast(Any, resultado).rowcount) == 0:
        session.rollback()
        raise AcaoInvalidaError("item mudou de estado; só se aprova um item em revisão")
    return item


def _cancela_publicacao(session: Session, publicacao: Publication, agora: datetime) -> bool:
    """Cancela a publicação e os jobs dela. Devolve False se ela mudou de estado no meio.

    Levanta `JobEmExecucaoError` se o envio está em execução. Quem chama confirma a transação.
    """
    cancela_jobs_pendentes(session, publicacao.id)
    # UPDATE condicionado ao estado lido (R6-1).
    resultado = session.execute(
        update(Publication)
        .where(Publication.id == publicacao.id, Publication.state == publicacao.state)
        .values(state="cancelado", updated_at=agora)
    )
    return int(cast(Any, resultado).rowcount) == 1


def envio_em_andamento(session: Session, item_id: int) -> bool:
    """Alguma publicação do item está sendo enviada agora (R12-30)."""
    estados: dict[int, str] = {
        publicacao_id: estado
        for publicacao_id, estado in session.execute(
            select(Publication.id, Publication.state).where(Publication.item_id == item_id)
        )
    }
    if "publicando" in estados.values():
        return True
    em_execucao = session.scalars(
        select(Job).where(Job.kind == KIND_PUBLICAR, Job.state == JobState.EM_EXECUCAO)
    )
    return any((job.payload or {}).get("publication_id") in estados for job in em_execucao)


def devolve_para_revisao(session: Session, item_id: int) -> set[str]:
    """Item aprovado cujo texto vai mudar volta à Revisão (R12-30, RN-03).

    Cancela as publicações que ainda não saíram. Devolve as redes que já receberam o vídeo
    (com ID) e ainda não concluíram: o texto delas não pode mudar. Item não aprovado fica como
    está. Levanta `JobEmExecucaoError` com envio em andamento. Não confirma a transação: quem
    chama troca o texto e confirma tudo junto, ou desfaz.
    """
    # Escreve primeiro: com a trava de escrita tomada, o que se lê abaixo não muda no meio.
    voltou = session.execute(
        update(Item)
        .where(Item.id == item_id, Item.state == ITEM_APROVADO)
        .values(state=ITEM_PARA_REVISAR, approved_at=None, scheduled_for=None)
    )
    if int(cast(Any, voltou).rowcount) == 0:
        return set()
    if envio_em_andamento(session, item_id):
        raise JobEmExecucaoError(f"item {item_id} com envio em andamento")
    agora = datetime.now(UTC)
    ja_recebidas: set[str] = set()
    for publicacao in session.scalars(select(Publication).where(Publication.item_id == item_id)):
        if publicacao.state not in _PUBLICACAO_CANCELAVEL:
            continue
        if publicacao.external_id is not None:
            ja_recebidas.add(publicacao.network)
        elif not _cancela_publicacao(session, publicacao, agora):
            raise JobEmExecucaoError(f"publicação {publicacao.id} mudou de estado")
    return ja_recebidas


def textos_aprovados_a_manter(session: Session, item_id: int, mudadas: set[str]) -> set[str]:
    """Redes de item aprovado cujo texto fica, para o LLM não desfazer a aprovação (R12-53).

    Vazio: o texto de uma publicação ativa vai mudar e o item precisa voltar à Revisão. Senão,
    nada volta nem é cancelado, e as redes da regra ou com publicação seguem com o texto
    aprovado (RN-03).
    """
    publicacoes = session.execute(
        select(Publication.network, Publication.state, Publication.external_id).where(
            Publication.item_id == item_id, Publication.state != "cancelado"
        )
    ).all()
    fixas = redes_ja_publicadas(session, item_id) | {
        p.network
        for p in publicacoes
        if p.state in _PUBLICACAO_CANCELAVEL and p.external_id is not None
    }
    # Tudo publicado: não há o que cancelar, e o item volta à Revisão como antes (R12-30).
    if all(p.state == "publicado" for p in publicacoes):
        fixas = set()
    # Vale a publicação que existe: a rede dela pode ter saído da regra depois de aprovada.
    ativas = {p.network for p in publicacoes}
    if mudadas & (ativas - fixas):
        return set()
    return ativas | set(_redes_da_regra(session))


def redes_ja_publicadas(session: Session, item_id: int) -> set[str]:
    """Redes do item sem conta por publicar: o texto delas não muda mais (R12-42).

    Têm publicação `publicado` e nenhuma conta que ainda receberia publicação nova.
    """
    # Import local: `pipeline.automatico` importa este módulo.
    from youchannel_engine.pipeline.automatico import (
        alvos_de_publicacao,
        contas_que_faltam,
        regra_ativa,
    )

    publicadas = set(
        session.scalars(
            select(Publication.network).where(
                Publication.item_id == item_id, Publication.state == "publicado"
            )
        )
    )
    regra = regra_ativa(session)
    contas, _ = alvos_de_publicacao(session, item_id, regra)
    faltam = contas_que_faltam(session, item_id, regra, contas)
    return publicadas - {conta.network for conta in faltam}


def descarta(session: Session, item_id: int) -> Item:
    """Descarta o item e cancela as publicações dele que ainda não saíram (RN-03, RF-05).

    Envio em andamento (`publicando`, ou job de envio em execução) impede o descarte.
    """
    item = _item(session, item_id)
    if item.state not in (ITEM_PARA_REVISAR, ITEM_APROVADO):
        raise AcaoInvalidaError(f"item está em '{item.state}'; não há o que descartar")
    publicacoes = session.scalars(select(Publication).where(Publication.item_id == item_id)).all()
    if any(p.state == "publicando" for p in publicacoes):
        raise AcaoInvalidaError("item com envio em andamento; tente de novo em instantes")
    agora = datetime.now(UTC)
    try:
        for publicacao in publicacoes:
            if publicacao.state in _PUBLICACAO_CANCELAVEL:
                # Se o worker ou o tique mudou a publicação no meio, o descarte é desfeito.
                if not _cancela_publicacao(session, publicacao, agora):
                    session.rollback()
                    raise AcaoInvalidaError(
                        "publicação mudou de estado; tente de novo em instantes"
                    )
    except JobEmExecucaoError:
        session.rollback()
        raise AcaoInvalidaError("item com envio em andamento; tente de novo em instantes") from None
    # Só descarta do estado lido (R10-7); com a trava de escrita já tomada, confere se uma
    # aprovação ou agendamento no meio não criou publicação que não foi cancelada.
    resultado = session.execute(
        update(Item)
        .where(Item.id == item_id, Item.state == item.state)
        .values(state=ITEM_DESCARTADO, approved_at=None, scheduled_for=None)
    )
    lidas = {p.id for p in publicacoes}
    atuais = session.execute(select(Publication.id).where(Publication.item_id == item_id))
    if int(cast(Any, resultado).rowcount) == 0 or not lidas.issuperset(atuais.scalars()):
        session.rollback()
        raise AcaoInvalidaError("item mudou de estado; tente de novo em instantes")
    session.commit()
    # RF-21: descartar pode deixar só redes já publicadas; a limpeza roda aqui também, e o
    # item continua `descartado` (a EF não define outro estado final para o descarte).
    try:
        limpar_se_concluido(cast(Engine, session.get_bind()), item_id, manter_estado=True)
    except Exception:
        _log.exception("limpeza do item %s falhou depois do descarte", item_id)
    session.refresh(item)
    return item

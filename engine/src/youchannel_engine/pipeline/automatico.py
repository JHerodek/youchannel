"""Modo automático (RF-06, RN-03): aprova sozinho e agenda as publicações nas redes da regra.

Só age com o modo automático ligado, um item transcrito com metadados e uma conta conectada
nas redes da regra. Sem conta, o item fica para revisão, sem agendamento.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from youchannel_engine import review, settings_store
from youchannel_engine.db.models import Account, CrosspostRule, Item, ItemMetadata, Publication
from youchannel_engine.pipeline.edit.etapas import derivado_final
from youchannel_engine.scheduler.crosspost import Regra, de_linha, horarios

# Sem regra de cross-posting, o modo automático publica só no YouTube, no mesmo horário.
REGRA_PADRAO = Regra(nome="padrao", redes=("youtube",), intervalo_minutos=0)
ESTADO_AGENDADO = "agendado"
ESTADO_CONTA_CONECTADA = "conectada"


def proxima_hora_cheia(agora: datetime, fuso: ZoneInfo) -> datetime:
    """Próxima hora cheia no fuso do usuário, devolvida em UTC (RN-09)."""
    local = agora.astimezone(fuso)
    proxima = local.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    return proxima.astimezone(UTC)


def regra_ativa(session: Session) -> Regra:
    """Primeira regra de cross-posting cadastrada (RF-12); sem regra, a padrão."""
    linha = session.scalars(select(CrosspostRule).order_by(CrosspostRule.id)).first()
    return de_linha(linha) if linha is not None else REGRA_PADRAO


def aplica_modo_automatico(engine: Engine, item_id: int, agora: datetime) -> bool:
    """Aprova e agenda o item nas redes da regra (RF-06, RF-12). Devolve se agendou."""
    with Session(engine) as session:
        if settings_store.valor(engine, "review_mode") != "automatico":
            return False
        item = session.get(Item, item_id)
        if item is None or item.state != "transcrito":
            return False
        regra = regra_ativa(session)
        contas = session.scalars(
            select(Account).where(
                Account.network.in_(regra.redes),
                Account.state == ESTADO_CONTA_CONECTADA,
            )
        ).all()
        metadados = {
            m.network: m
            for m in session.scalars(
                select(ItemMetadata).where(
                    ItemMetadata.item_id == item_id, ItemMetadata.network.in_(regra.redes)
                )
            ).all()
        }
        # Só agenda numa rede com conta conectada e metadados gerados para ela.
        contas = [c for c in contas if c.network in metadados]
        if not contas:
            return False
        fuso = ZoneInfo(settings_store.valor(engine, "timezone"))
        horario = proxima_hora_cheia(agora, fuso)
        horario_da_rede = dict(horarios(regra, horario))
        review.aprova(session, item_id, horario, agora=agora)
        # O vídeo publicado é o final da cadeia de edição (F4-T06); sem etapa, o bruto.
        final = derivado_final(engine, item_id)
        derivado_id = final.id if final is not None else None
        for conta in contas:
            session.add(
                Publication(
                    item_id=item_id,
                    account_id=conta.id,
                    derivative_id=derivado_id,
                    metadata_id=metadados[conta.network].id,
                    network=conta.network,
                    scheduled_for=horario_da_rede[conta.network],
                    state=ESTADO_AGENDADO,
                    created_at=agora,
                    updated_at=agora,
                )
            )
        session.commit()
        return True

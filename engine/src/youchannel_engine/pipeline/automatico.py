"""Modo automático (RF-06, RN-03): aprova sozinho e cria a publicação agendada no YouTube.

Só age com o modo automático ligado, um item transcrito com metadados e uma conta YouTube
conectada. Sem conta, o item fica para revisão, sem agendamento.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from youchannel_engine import review, settings_store
from youchannel_engine.db.models import Account, Item, ItemMetadata, Publication

REDE_AUTOMATICA = "youtube"
ESTADO_AGENDADO = "agendado"
ESTADO_CONTA_CONECTADA = "conectada"


def proxima_hora_cheia(agora: datetime, fuso: ZoneInfo) -> datetime:
    """Próxima hora cheia no fuso do usuário, devolvida em UTC (RN-09)."""
    local = agora.astimezone(fuso)
    proxima = local.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    return proxima.astimezone(UTC)


def aplica_modo_automatico(engine: Engine, item_id: int, agora: datetime) -> bool:
    """Aprova e agenda o item se as condições do RF-06 valem. Devolve se agendou."""
    with Session(engine) as session:
        if settings_store.valor(engine, "review_mode") != "automatico":
            return False
        item = session.get(Item, item_id)
        if item is None or item.state != "transcrito":
            return False
        contas = session.scalars(
            select(Account).where(
                Account.network == REDE_AUTOMATICA,
                Account.state == ESTADO_CONTA_CONECTADA,
            )
        ).all()
        if not contas:
            return False
        metadado = session.scalars(
            select(ItemMetadata).where(
                ItemMetadata.item_id == item_id, ItemMetadata.network == REDE_AUTOMATICA
            )
        ).first()
        if metadado is None:
            return False
        fuso = ZoneInfo(settings_store.valor(engine, "timezone"))
        horario = proxima_hora_cheia(agora, fuso)
        review.aprova(session, item_id, horario, agora=agora)
        for conta in contas:
            session.add(
                Publication(
                    item_id=item_id,
                    account_id=conta.id,
                    derivative_id=None,
                    metadata_id=metadado.id,
                    network=REDE_AUTOMATICA,
                    scheduled_for=horario,
                    state=ESTADO_AGENDADO,
                    created_at=agora,
                    updated_at=agora,
                )
            )
        session.commit()
        return True

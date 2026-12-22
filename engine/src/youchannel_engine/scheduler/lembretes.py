"""Lembretes de compromisso (RF-30, F6-1-T03).

O scheduler marca, uma única vez, cada compromisso ativo cujo lembrete venceu. O app consulta a
lista e mostra a notificação do Windows (F6-1-T04). Gravar a marca evita repetir o aviso ao
consultar de novo ou ao reabrir o app.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from youchannel_engine.db.models import Appointment

ESTADO_ATIVO = "ativo"


@dataclass(frozen=True)
class LembreteVencido:
    id: int
    kind: str
    title: str
    starts_at: datetime
    ends_at: datetime


def lembretes_vencidos(engine: Engine, agora: datetime) -> list[LembreteVencido]:
    """Devolve os compromissos cujo lembrete venceu agora e marca o disparo. Não repete.

    Compromisso já encerrado não dispara, nem com o lembrete re-armado (R13-04).
    """
    with Session(engine) as session:
        candidatos = session.scalars(
            select(Appointment).where(
                Appointment.state == ESTADO_ATIVO,
                Appointment.reminder_minutes.is_not(None),
                Appointment.reminder_fired_at.is_(None),
                Appointment.ends_at > agora,
            )
        ).all()
        vencidos: list[LembreteVencido] = []
        for compromisso in candidatos:
            aviso = compromisso.starts_at - timedelta(minutes=compromisso.reminder_minutes or 0)
            if aviso <= agora:
                compromisso.reminder_fired_at = agora
                vencidos.append(
                    LembreteVencido(
                        id=compromisso.id,
                        kind=compromisso.kind,
                        title=compromisso.title,
                        starts_at=compromisso.starts_at,
                        ends_at=compromisso.ends_at,
                    )
                )
        session.commit()
        return vencidos

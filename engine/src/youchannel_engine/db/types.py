"""Tipos SQLAlchemy próprios do motor."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import DateTime
from sqlalchemy.engine import Dialect
from sqlalchemy.types import TypeDecorator


class UtcDateTime(TypeDecorator[datetime]):
    """Data guardada em UTC (RN-09).

    O SQLite não guarda fuso horário. Por isso a gravação converte para UTC e rejeita
    datas sem fuso; a leitura devolve a data já com `tzinfo=UTC`.
    """

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        if value.utcoffset() is None:
            raise ValueError("data sem fuso horário: use datetime com tzinfo (RN-09)")
        return value.astimezone(UTC).replace(tzinfo=None)

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        return value.replace(tzinfo=UTC)

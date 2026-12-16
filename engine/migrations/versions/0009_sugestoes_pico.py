"""Sugestões de horário de pico a partir das métricas (F5-T07, RF-28).

Tabela nova: uma linha por rede, dia e hora, com o estado da sugestão.

Revision ID: 0009_sugestoes_pico
Revises: 0008_metricas_publicacao
Create Date: 2026-12-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009_sugestoes_pico"
down_revision: str | None = "0008_metricas_publicacao"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "sugestoes_pico",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("network", sa.String(length=32), nullable=False),
        sa.Column("weekday", sa.Integer(), nullable=False),
        sa.Column("hour", sa.Integer(), nullable=False),
        sa.Column("state", sa.String(length=16), nullable=False),
        sa.Column("media_slot", sa.Float(), nullable=False),
        sa.Column("media_canal", sa.Float(), nullable=False),
        sa.Column("amostras", sa.Integer(), nullable=False),
        sa.Column("criada_em", sa.DateTime(), nullable=False),
        sa.Column("decidida_em", sa.DateTime(), nullable=True),
        sa.UniqueConstraint(
            "network", "weekday", "hour", name="uq_sugestoes_pico_network_weekday_hour"
        ),
        sa.CheckConstraint("weekday BETWEEN 0 AND 6", name="weekday_range"),
        sa.CheckConstraint("hour BETWEEN 0 AND 23", name="hour_range"),
    )


def downgrade() -> None:
    op.drop_table("sugestoes_pico")

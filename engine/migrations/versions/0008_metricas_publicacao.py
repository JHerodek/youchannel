"""Métricas de publicação por coleta (F5-T05b, RF-26).

Tabela nova: uma linha por coleta, com o período consultado e a data da coleta.

Revision ID: 0008_metricas_publicacao
Revises: 0007_etapas_do_item
Create Date: 2026-12-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008_metricas_publicacao"
down_revision: str | None = "0007_etapas_do_item"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "metricas_publicacao",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "publication_id",
            sa.Integer(),
            sa.ForeignKey("publications.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("inicio", sa.Date(), nullable=False),
        sa.Column("fim", sa.Date(), nullable=False),
        sa.Column("coletado_em", sa.DateTime(), nullable=False),
        sa.Column("valores", sa.JSON(), nullable=False),
    )
    op.create_index(
        "ix_metricas_publicacao_publication_id", "metricas_publicacao", ["publication_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_metricas_publicacao_publication_id", table_name="metricas_publicacao")
    op.drop_table("metricas_publicacao")

"""Esquema inicial: tabela `meta` (metadados da instalação).

Revision ID: 0001_esquema_inicial
Revises:
Create Date: 2026-12-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001_esquema_inicial"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "meta",
        sa.Column("chave", sa.String(64), primary_key=True),
        sa.Column("valor", sa.Text(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("meta")

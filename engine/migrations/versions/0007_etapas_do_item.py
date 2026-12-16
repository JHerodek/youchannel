"""Escolha de etapas de edição por vídeo (F4-T06, RF-22).

`items.etapas` guarda só as etapas com escolha explícita feita na Revisão; sem ela vale o padrão
das Configurações. Coluna nova e nula: nada a migrar.

Revision ID: 0007_etapas_do_item
Revises: 0006_aprovacao_do_item
Create Date: 2026-12-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007_etapas_do_item"
down_revision: str | None = "0006_aprovacao_do_item"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("items") as lote:
        lote.add_column(sa.Column("etapas", sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("items") as lote:
        lote.drop_column("etapas")

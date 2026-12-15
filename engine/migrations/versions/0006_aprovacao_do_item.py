"""Aprovação do item na revisão (F2-4-T03b, RF-05, RN-03).

`items.approved_at` guarda quando o usuário aprovou; `items.scheduled_for` guarda o horário
que ele escolheu. A publicação só é criada quando houver conta e derivado (F2-4-T05).

Revision ID: 0006_aprovacao_do_item
Revises: 0005_sessao_upload
Create Date: 2026-12-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006_aprovacao_do_item"
down_revision: str | None = "0005_sessao_upload"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("items") as lote:
        lote.add_column(sa.Column("approved_at", sa.DateTime(), nullable=True))
        lote.add_column(sa.Column("scheduled_for", sa.DateTime(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("items") as lote:
        lote.drop_column("scheduled_for")
        lote.drop_column("approved_at")

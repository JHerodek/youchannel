"""Texto escrito à mão vence o LLM (R12-43).

`item_metadata.manual` marca o texto que o usuário escreveu ou editou: uma geração do LLM que
termine depois não o troca.

Revision ID: 0020_texto_manual
Revises: 0019_texto_antigo
Create Date: 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0020_texto_manual"
down_revision: str | None = "0019_texto_antigo"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "item_metadata",
        sa.Column("manual", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    # DROP COLUMN direto: o `batch_alter_table` recriaria a tabela, que `publications` referencia.
    op.drop_column("item_metadata", "manual")

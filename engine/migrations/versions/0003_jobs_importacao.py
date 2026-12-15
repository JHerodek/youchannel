"""Jobs de importação: `jobs.item_id` opcional e `jobs.payload` (F2-1-T03).

O job "importar" nasce antes de existir item: a rota só enfileira, e o worker de
importação (F2-2-T01) cria os itens. Por isso o `item_id` pode ficar nulo, e o
`payload` guarda a entrada do job (os caminhos a importar).

O `downgrade` apaga os jobs sem item, porque o esquema anterior não os aceita.

Revision ID: 0003_jobs_importacao
Revises: 0002_modelos_dados
Create Date: 2026-12-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_jobs_importacao"
down_revision: str | None = "0002_modelos_dados"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("jobs") as lote:
        lote.alter_column("item_id", existing_type=sa.Integer(), nullable=True)
        lote.add_column(sa.Column("payload", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.execute("DELETE FROM jobs WHERE item_id IS NULL")
    with op.batch_alter_table("jobs") as lote:
        lote.drop_column("payload")
        lote.alter_column("item_id", existing_type=sa.Integer(), nullable=False)

"""Resultado dos jobs e avisos dos itens (F2-2-T01).

`jobs.result` guarda o resultado do job de importação (contagens e arquivos ignorados
com motivo). `items.warnings` guarda os avisos do vídeo, como duração acima de 15 min
ou tamanho acima de 2 GB (RF-01, RNF-12).

Revision ID: 0004_resultado_e_avisos
Revises: 0003_jobs_importacao
Create Date: 2026-12-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_resultado_e_avisos"
down_revision: str | None = "0003_jobs_importacao"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("jobs") as lote:
        lote.add_column(sa.Column("result", sa.JSON(), nullable=True))
    with op.batch_alter_table("items") as lote:
        lote.add_column(
            sa.Column("warnings", sa.JSON(), nullable=False, server_default=sa.text("'[]'"))
        )


def downgrade() -> None:
    with op.batch_alter_table("items") as lote:
        lote.drop_column("warnings")
    with op.batch_alter_table("jobs") as lote:
        lote.drop_column("result")

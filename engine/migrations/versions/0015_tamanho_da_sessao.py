"""Tamanho do arquivo da sessão de upload (R8-1).

`publications.upload_size` guarda o tamanho com que a sessão de `upload_url` (ou
`previous_upload_url`) foi aberta: a rede só responde a consultas com esse total.

Revision ID: 0015_tamanho_da_sessao
Revises: 0014_sessao_anterior
Create Date: 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0015_tamanho_da_sessao"
down_revision: str | None = "0014_sessao_anterior"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("publications") as lote:
        lote.add_column(sa.Column("upload_size", sa.Integer(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("publications") as lote:
        lote.drop_column("upload_size")

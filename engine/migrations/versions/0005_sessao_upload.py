"""Sessão de upload retomável guardada na publicação (F2-3-T03, RF-27).

`publications.upload_url` guarda a URL da sessão do YouTube para o envio continuar do ponto
confirmado depois de reinício do app.

Revision ID: 0005_sessao_upload
Revises: 0004_resultado_e_avisos
Create Date: 2026-12-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005_sessao_upload"
down_revision: str | None = "0004_resultado_e_avisos"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("publications") as lote:
        lote.add_column(sa.Column("upload_url", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("publications") as lote:
        lote.drop_column("upload_url")

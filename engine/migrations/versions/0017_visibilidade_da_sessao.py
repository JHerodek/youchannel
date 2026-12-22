"""Visibilidade da sessão de upload (R11-1).

`publications.upload_visibility` guarda a visibilidade com que a sessão do YouTube de `upload_url`
foi aberta: se a configuração mudou, a sessão não é retomada.

Revision ID: 0017_visibilidade_da_sessao
Revises: 0016_horario_publico_da_sessao
Create Date: 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0017_visibilidade_da_sessao"
down_revision: str | None = "0016_horario_publico_da_sessao"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("publications") as lote:
        lote.add_column(sa.Column("upload_visibility", sa.String(16), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("publications") as lote:
        lote.drop_column("upload_visibility")

"""Visibilidade antiga do vídeo recuperado (R12-4).

`publications.stale_visibility` guarda a visibilidade com que o vídeo recuperado de uma sessão
antiga ficou no YouTube, quando difere da atual: o usuário precisa ajustar no Studio.

Revision ID: 0018_visibilidade_antiga
Revises: 0017_visibilidade_da_sessao
Create Date: 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0018_visibilidade_antiga"
down_revision: str | None = "0017_visibilidade_da_sessao"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("publications") as lote:
        lote.add_column(sa.Column("stale_visibility", sa.String(16), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("publications") as lote:
        lote.drop_column("stale_visibility")

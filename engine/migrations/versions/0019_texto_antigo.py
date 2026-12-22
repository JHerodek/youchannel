"""Texto antigo do vídeo recuperado (R12-36).

`publications.upload_text_hash` guarda a impressão do texto com que a sessão foi aberta;
`publications.stale_text` marca o vídeo recuperado de uma sessão com outro texto: o usuário
precisa ajustar na rede.

Revision ID: 0019_texto_antigo
Revises: 0018_visibilidade_antiga
Create Date: 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0019_texto_antigo"
down_revision: str | None = "0018_visibilidade_antiga"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("publications") as lote:
        lote.add_column(sa.Column("upload_text_hash", sa.String(64), nullable=True))
        lote.add_column(sa.Column("stale_text", sa.Boolean(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("publications") as lote:
        lote.drop_column("stale_text")
        lote.drop_column("upload_text_hash")

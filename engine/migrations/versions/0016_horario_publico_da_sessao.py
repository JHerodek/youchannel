"""Horário público da sessão de upload (R10-16).

`publications.upload_public_at` guarda o horário com que a sessão do YouTube que leva o vídeo a
público foi aberta. Se o vídeo acaba vindo dela e o horário mudou, o usuário é avisado.

Revision ID: 0016_horario_publico_da_sessao
Revises: 0015_tamanho_da_sessao
Create Date: 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0016_horario_publico_da_sessao"
down_revision: str | None = "0015_tamanho_da_sessao"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("publications") as lote:
        lote.add_column(sa.Column("upload_public_at", sa.DateTime(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("publications") as lote:
        lote.drop_column("upload_public_at")

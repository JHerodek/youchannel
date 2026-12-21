"""Sessão de upload anterior a um reagendamento (R7-1).

`publications.previous_upload_url` guarda a sessão do YouTube que o reagendamento deixou de usar.
Antes de abrir outra, o envio pergunta à rede se ela já virou vídeo.

Revision ID: 0014_sessao_anterior
Revises: 0013_analise_de_comentarios
Create Date: 2026-12-21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0014_sessao_anterior"
down_revision: str | None = "0013_analise_de_comentarios"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("publications") as lote:
        lote.add_column(sa.Column("previous_upload_url", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("publications") as lote:
        lote.drop_column("previous_upload_url")

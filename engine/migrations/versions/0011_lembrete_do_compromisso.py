"""Marca de disparo do lembrete do compromisso (F6-1-T03, RF-30).

Coluna nova em `appointments`: o motor grava quando o lembrete venceu, para não repetir o aviso.

Revision ID: 0011_lembrete_do_compromisso
Revises: 0010_compromissos_e_vinculos
Create Date: 2026-12-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011_lembrete_do_compromisso"
down_revision: str | None = "0010_compromissos_e_vinculos"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("appointments") as lote:
        lote.add_column(sa.Column("reminder_fired_at", sa.DateTime(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("appointments") as lote:
        lote.drop_column("reminder_fired_at")

"""Comentários dos vídeos do canal, sem dados do autor (F6-2-T02, RF-32, RN-18).

Tabela nova `comentarios`: texto, datas, curtidas e os IDs externos do comentário, do vídeo e do
pai. Não há coluna de autor de propósito (RN-18).

Revision ID: 0012_comentarios
Revises: 0011_lembrete_do_compromisso
Create Date: 2026-12-17
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012_comentarios"
down_revision: str | None = "0011_lembrete_do_compromisso"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "comentarios",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("rede", sa.String(length=32), nullable=False),
        sa.Column("id_externo", sa.String(length=255), nullable=False),
        sa.Column("id_video_externo", sa.String(length=255), nullable=False),
        sa.Column("id_pai", sa.String(length=255), nullable=True),
        sa.Column("texto", sa.Text(), nullable=False),
        sa.Column("publicado_em", sa.DateTime(), nullable=False),
        sa.Column("curtidas", sa.Integer(), nullable=False),
        sa.Column("coletado_em", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("rede", "id_externo", name="uq_comentarios_rede_id_externo"),
    )
    op.create_index("ix_comentarios_video", "comentarios", ["rede", "id_video_externo"])


def downgrade() -> None:
    op.drop_index("ix_comentarios_video", table_name="comentarios")
    op.drop_table("comentarios")

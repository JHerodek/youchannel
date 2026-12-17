"""Classificação dos comentários e temas do canal (F6-2-T03, RF-33).

Tabelas novas: `classificacoes_de_comentario` (uma categoria por comentário) e `temas_sugeridos`
(tema, menções contadas no app e exemplos de texto).

Revision ID: 0013_analise_de_comentarios
Revises: 0012_comentarios
Create Date: 2026-12-17
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013_analise_de_comentarios"
down_revision: str | None = "0012_comentarios"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "classificacoes_de_comentario",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "comentario_id",
            sa.Integer(),
            sa.ForeignKey("comentarios.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("categoria", sa.String(length=32), nullable=False),
        sa.Column("analisado_em", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("comentario_id", name="uq_classificacoes_comentario"),
    )
    op.create_table(
        "temas_sugeridos",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tema", sa.String(length=200), nullable=False),
        sa.Column("mencoes", sa.Integer(), nullable=False),
        sa.Column("exemplos", sa.JSON(), nullable=False),
        sa.Column("analisado_em", sa.DateTime(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("temas_sugeridos")
    op.drop_table("classificacoes_de_comentario")

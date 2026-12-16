"""Compromissos e vínculos com o Google Agenda (F6-1-T02, RF-30, RF-31).

Tabelas novas: `appointments` (compromisso, datas em UTC) e `calendar_links` (vínculo 1:1
com um compromisso ou uma publicação).

Revision ID: 0010_compromissos_e_vinculos
Revises: 0009_sugestoes_pico
Create Date: 2026-12-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010_compromissos_e_vinculos"
down_revision: str | None = "0009_sugestoes_pico"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "appointments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("all_day", sa.Boolean(), nullable=False),
        sa.Column("starts_at", sa.DateTime(), nullable=False),
        sa.Column("ends_at", sa.DateTime(), nullable=False),
        sa.Column("location", sa.String(length=500), nullable=True),
        sa.Column("link", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("reminder_minutes", sa.Integer(), nullable=True),
        sa.Column("state", sa.String(length=16), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("ends_at > starts_at", name="ends_after_start"),
        sa.CheckConstraint(
            "kind IN ('gravacao', 'reuniao', 'parceria', 'prazo', 'outro')",
            name="kind_values",
        ),
        sa.CheckConstraint("state IN ('ativo', 'cancelado')", name="state_values"),
    )
    op.create_table(
        "calendar_links",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "appointment_id",
            sa.Integer(),
            sa.ForeignKey("appointments.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "publication_id",
            sa.Integer(),
            sa.ForeignKey("publications.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("google_event_id", sa.String(length=255), nullable=False),
        sa.Column("remote_etag", sa.String(length=255), nullable=True),
        sa.Column("synced_at", sa.DateTime(), nullable=True),
        sa.CheckConstraint(
            "(appointment_id IS NULL) <> (publication_id IS NULL)",
            name="exactly_one_target",
        ),
        sa.UniqueConstraint("appointment_id", name="uq_calendar_links_appointment"),
        sa.UniqueConstraint("publication_id", name="uq_calendar_links_publication"),
        sa.UniqueConstraint("google_event_id", name="uq_calendar_links_google_event"),
    )


def downgrade() -> None:
    op.drop_table("calendar_links")
    op.drop_table("appointments")

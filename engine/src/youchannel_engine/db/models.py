"""Modelos SQLAlchemy do banco por instalação (EF seção 10).

Convenções:
- identificadores em inglês; textos da interface ficam fora do banco;
- datas em UTC pelo tipo `UtcDateTime` (RN-09);
- tokens OAuth e chave do LLM nunca entram aqui (RN-08);
- estados são textos validados pela aplicação nas tarefas que os usam (fila em F2-1-T02).

Toda mudança de modelo precisa de uma migração Alembic com `downgrade` em
`engine/migrations/versions/`; `test_rn09_modelos_batem_com_migracao` confere isso.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    Float,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    String,
    Text,
    UniqueConstraint,
    false,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from youchannel_engine.db.types import UtcDateTime

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    # Nomes explícitos evitam que o Alembic gere alterações diferentes em cada banco.
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


def _utc_now() -> datetime:
    return datetime.now(UTC)


class Item(Base):
    """Vídeo bruto importado (RF-01)."""

    __tablename__ = "items"

    id: Mapped[int] = mapped_column(primary_key=True)
    source_path: Mapped[str] = mapped_column(String(1024))
    file_hash: Mapped[str] = mapped_column(String(64), index=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    width: Mapped[int | None] = mapped_column(Integer)
    height: Mapped[int | None] = mapped_column(Integer)
    state: Mapped[str] = mapped_column(String(32))
    # Avisos do vídeo, por código (duração ou tamanho acima do recomendado; RF-01).
    warnings: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list, server_default=text("'[]'")
    )
    # Escolha de etapas de edição deste vídeo (RF-22): só as etapas com valor explícito; sem
    # chave, vale o padrão das Configurações.
    etapas: Mapped[dict[str, bool] | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime(), default=_utc_now)
    # Revisão (RF-05): quando o usuário aprovou e o horário escolhido para publicar.
    approved_at: Mapped[datetime | None] = mapped_column(UtcDateTime())
    scheduled_for: Mapped[datetime | None] = mapped_column(UtcDateTime())


class Transcript(Base):
    """Transcrição de um item, com segmentos e palavras (RF-03)."""

    __tablename__ = "transcripts"

    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("items.id", ondelete="CASCADE"), index=True)
    language: Mapped[str] = mapped_column(String(16))
    text: Mapped[str] = mapped_column(Text)
    segments: Mapped[list[dict[str, Any]]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime(), default=_utc_now)


class Derivative(Base):
    """Arquivo derivado do item: corte, 9:16, legendado, thumbnail ou capa."""

    __tablename__ = "derivatives"

    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("items.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(32))
    path: Mapped[str] = mapped_column(String(1024))
    params: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime(), default=_utc_now)


class ItemMetadata(Base):
    """Metadados de SEO de um item para uma rede (RF-04).

    Chamada `item_metadata` na tabela porque `metadata` é atributo reservado do
    SQLAlchemy.
    """

    __tablename__ = "item_metadata"
    __table_args__ = (
        UniqueConstraint("item_id", "network", name="uq_item_metadata_item_id_network"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("items.id", ondelete="CASCADE"), index=True)
    network: Mapped[str] = mapped_column(String(32))
    title: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text)
    hashtags: Mapped[list[str]] = mapped_column(JSON)
    tags: Mapped[list[str]] = mapped_column(JSON)
    adjusted: Mapped[bool] = mapped_column(Boolean, default=False)
    # Escrito ou editado pelo usuário: o LLM não troca este texto (R12-43).
    manual: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    created_at: Mapped[datetime] = mapped_column(UtcDateTime(), default=_utc_now)


class Account(Base):
    """Conta conectada a uma rede. O token fica no cofre do sistema (RN-08)."""

    __tablename__ = "accounts"
    __table_args__ = (
        UniqueConstraint("network", "external_id", name="uq_accounts_network_external_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    network: Mapped[str] = mapped_column(String(32))
    display_name: Mapped[str] = mapped_column(String(255))
    external_id: Mapped[str] = mapped_column(String(255))
    state: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(UtcDateTime(), default=_utc_now)


class Publication(Base):
    """Publicação agendada de um item numa conta (RF-08 a RF-10)."""

    __tablename__ = "publications"

    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("items.id", ondelete="CASCADE"), index=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    derivative_id: Mapped[int | None] = mapped_column(
        ForeignKey("derivatives.id", ondelete="SET NULL")
    )
    metadata_id: Mapped[int | None] = mapped_column(
        ForeignKey("item_metadata.id", ondelete="SET NULL")
    )
    network: Mapped[str] = mapped_column(String(32))
    scheduled_for: Mapped[datetime | None] = mapped_column(UtcDateTime())
    state: Mapped[str] = mapped_column(String(32))
    external_id: Mapped[str | None] = mapped_column(String(255))
    url: Mapped[str | None] = mapped_column(Text)
    upload_url: Mapped[str | None] = mapped_column(Text)
    previous_upload_url: Mapped[str | None] = mapped_column(Text)
    # Tamanho do arquivo com que a sessão guardada (uma das duas acima) foi aberta.
    upload_size: Mapped[int | None]
    # Horário em que o vídeo dessa sessão fica público (R10-16); nulo se a sessão não é pública.
    upload_public_at: Mapped[datetime | None] = mapped_column(UtcDateTime())
    # Visibilidade com que a sessão do YouTube de `upload_url` foi aberta (R11-1).
    upload_visibility: Mapped[str | None] = mapped_column(String(16))
    # Visibilidade antiga com que o vídeo recuperado ficou no YouTube (R12-4).
    stale_visibility: Mapped[str | None] = mapped_column(String(16))
    # Impressão do texto com que a sessão de `upload_url` foi aberta (R12-36).
    upload_text_hash: Mapped[str | None] = mapped_column(String(64))
    # O vídeo recuperado ficou na rede com o texto antigo (R12-36).
    stale_text: Mapped[bool | None]
    created_at: Mapped[datetime] = mapped_column(UtcDateTime(), default=_utc_now)
    updated_at: Mapped[datetime] = mapped_column(UtcDateTime(), default=_utc_now)


class PublicationAttempt(Base):
    """Tentativa de envio de uma publicação (log de RF-14)."""

    __tablename__ = "publication_attempts"

    id: Mapped[int] = mapped_column(primary_key=True)
    publication_id: Mapped[int] = mapped_column(
        ForeignKey("publications.id", ondelete="CASCADE"), index=True
    )
    started_at: Mapped[datetime] = mapped_column(UtcDateTime())
    finished_at: Mapped[datetime | None] = mapped_column(UtcDateTime())
    result: Mapped[str] = mapped_column(String(32))
    error_code: Mapped[str | None] = mapped_column(String(64))
    error_message: Mapped[str | None] = mapped_column(Text)


class MetricaDaPublicacao(Base):
    """Métricas de uma publicação num período, com a data da coleta (RF-26)."""

    __tablename__ = "metricas_publicacao"

    id: Mapped[int] = mapped_column(primary_key=True)
    publication_id: Mapped[int] = mapped_column(
        ForeignKey("publications.id", ondelete="CASCADE"), index=True
    )
    inicio: Mapped[date] = mapped_column(Date())
    fim: Mapped[date] = mapped_column(Date())
    coletado_em: Mapped[datetime] = mapped_column(UtcDateTime())
    valores: Mapped[dict[str, float]] = mapped_column(JSON)


class Job(Base):
    """Job da fila persistida em SQLite (RF-02, RN-06).

    `item_id` fica nulo no job de importação, que nasce antes de existir item (F2-1-T03).
    `payload` guarda a entrada do job (por exemplo, os caminhos a importar).
    """

    __tablename__ = "jobs"
    __table_args__ = (
        CheckConstraint("progress BETWEEN 0 AND 100", name="progress_range"),
        Index("ix_jobs_state_next_run_at", "state", "next_run_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int | None] = mapped_column(
        ForeignKey("items.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(32))
    state: Mapped[str] = mapped_column(String(32))
    payload: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    # Resultado do job quando ele termina (ex.: arquivos ignorados na importação).
    result: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    progress: Mapped[int] = mapped_column(Integer, default=0)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    next_run_at: Mapped[datetime | None] = mapped_column(UtcDateTime())
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime(), default=_utc_now)
    updated_at: Mapped[datetime] = mapped_column(UtcDateTime(), default=_utc_now)


class Setting(Base):
    """Configuração chave-valor da instalação (RF-22)."""

    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text)


class PeakHour(Base):
    """Horário de pico de uma rede por dia da semana (RF-11, RN-16)."""

    __tablename__ = "peak_hours"
    __table_args__ = (
        UniqueConstraint("network", "weekday", "hour", name="uq_peak_hours_network_weekday_hour"),
        CheckConstraint("weekday BETWEEN 0 AND 6", name="weekday_range"),
        CheckConstraint("hour BETWEEN 0 AND 23", name="hour_range"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    network: Mapped[str] = mapped_column(String(32))
    weekday: Mapped[int] = mapped_column(Integer)
    hour: Mapped[int] = mapped_column(Integer)


class CrosspostRule(Base):
    """Regra de cross-posting: redes em ordem e intervalo entre elas (RF-12, RN-10)."""

    __tablename__ = "crosspost_rules"
    __table_args__ = (CheckConstraint("interval_minutes >= 0", name="interval_non_negative"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(128))
    networks: Mapped[list[str]] = mapped_column(JSON)
    interval_minutes: Mapped[int] = mapped_column(Integer, default=0)


class SugestaoDePico(Base):
    """Sugestão de horário de pico a partir das métricas do canal (RF-28, F5-T07).

    Uma linha por rede, dia e hora. O estado sai de `pendente` uma vez, para `aceita` ou
    `recusada`; a recusa não volta, para não repetir a mesma sugestão.
    """

    __tablename__ = "sugestoes_pico"
    __table_args__ = (
        UniqueConstraint(
            "network", "weekday", "hour", name="uq_sugestoes_pico_network_weekday_hour"
        ),
        CheckConstraint("weekday BETWEEN 0 AND 6", name="weekday_range"),
        CheckConstraint("hour BETWEEN 0 AND 23", name="hour_range"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    network: Mapped[str] = mapped_column(String(32))
    weekday: Mapped[int] = mapped_column(Integer)
    hour: Mapped[int] = mapped_column(Integer)
    state: Mapped[str] = mapped_column(String(16))
    media_slot: Mapped[float] = mapped_column(Float())
    media_canal: Mapped[float] = mapped_column(Float())
    amostras: Mapped[int] = mapped_column(Integer)
    criada_em: Mapped[datetime] = mapped_column(UtcDateTime())
    decidida_em: Mapped[datetime | None] = mapped_column(UtcDateTime())


class Appointment(Base):
    """Compromisso do usuário que não é publicação (RF-30, F6-1-T02).

    Datas em UTC pelo `UtcDateTime` (RN-09). Para dia inteiro, `all_day` é verdadeiro e
    `starts_at`/`ends_at` marcam o início e o fim do dia no fuso do usuário, convertidos para UTC.
    """

    __tablename__ = "appointments"
    __table_args__ = (
        CheckConstraint("ends_at > starts_at", name="ends_after_start"),
        CheckConstraint(
            "kind IN ('gravacao', 'reuniao', 'parceria', 'prazo', 'outro')",
            name="kind_values",
        ),
        CheckConstraint("state IN ('ativo', 'cancelado')", name="state_values"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(16))
    title: Mapped[str] = mapped_column(String(200))
    all_day: Mapped[bool] = mapped_column(Boolean, default=False)
    starts_at: Mapped[datetime] = mapped_column(UtcDateTime())
    ends_at: Mapped[datetime] = mapped_column(UtcDateTime())
    location: Mapped[str | None] = mapped_column(String(500))
    link: Mapped[str | None] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text)
    reminder_minutes: Mapped[int | None] = mapped_column(Integer)
    reminder_fired_at: Mapped[datetime | None] = mapped_column(UtcDateTime())
    state: Mapped[str] = mapped_column(String(16), default="ativo")
    created_at: Mapped[datetime] = mapped_column(UtcDateTime(), default=_utc_now)
    updated_at: Mapped[datetime] = mapped_column(UtcDateTime(), default=_utc_now)


class Comentario(Base):
    """Comentário de vídeo do canal (RF-32, F6-2-T02). Sem dados do autor (RN-18): nada de nome,
    ID de canal, foto ou link. Só texto, datas, curtidas e os IDs para ligar ao vídeo e ao pai."""

    __tablename__ = "comentarios"
    __table_args__ = (
        UniqueConstraint("rede", "id_externo", name="uq_comentarios_rede_id_externo"),
        Index("ix_comentarios_video", "rede", "id_video_externo"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    rede: Mapped[str] = mapped_column(String(32))
    id_externo: Mapped[str] = mapped_column(String(255))
    id_video_externo: Mapped[str] = mapped_column(String(255))
    id_pai: Mapped[str | None] = mapped_column(String(255))
    texto: Mapped[str] = mapped_column(Text)
    publicado_em: Mapped[datetime] = mapped_column(UtcDateTime())
    curtidas: Mapped[int] = mapped_column(Integer, default=0)
    coletado_em: Mapped[datetime] = mapped_column(UtcDateTime(), default=_utc_now)


class ClassificacaoDoComentario(Base):
    """Categoria de um comentário pelo LLM (RF-33, F6-2-T03). Uma por comentário."""

    __tablename__ = "classificacoes_de_comentario"
    __table_args__ = (UniqueConstraint("comentario_id", name="uq_classificacoes_comentario"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    comentario_id: Mapped[int] = mapped_column(ForeignKey("comentarios.id", ondelete="CASCADE"))
    categoria: Mapped[str] = mapped_column(String(32))
    analisado_em: Mapped[datetime] = mapped_column(UtcDateTime())


class TemaSugerido(Base):
    """Tema do canal com as menções contadas localmente e até 3 comentários de exemplo (RF-33)."""

    __tablename__ = "temas_sugeridos"

    id: Mapped[int] = mapped_column(primary_key=True)
    tema: Mapped[str] = mapped_column(String(200))
    mencoes: Mapped[int] = mapped_column(Integer)
    exemplos: Mapped[list[str]] = mapped_column(JSON)
    analisado_em: Mapped[datetime] = mapped_column(UtcDateTime())


class CalendarLink(Base):
    """Vínculo 1:1 entre um compromisso ou uma publicação e um evento do Google Agenda (RF-31).

    Exatamente um dos dois alvos é preenchido. `remote_etag` é a versão remota usada para
    resolver conflito pela edição mais recente (RN-19).
    """

    __tablename__ = "calendar_links"
    __table_args__ = (
        CheckConstraint(
            "(appointment_id IS NULL) <> (publication_id IS NULL)",
            name="exactly_one_target",
        ),
        UniqueConstraint("appointment_id", name="uq_calendar_links_appointment"),
        UniqueConstraint("publication_id", name="uq_calendar_links_publication"),
        UniqueConstraint("google_event_id", name="uq_calendar_links_google_event"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    appointment_id: Mapped[int | None] = mapped_column(
        ForeignKey("appointments.id", ondelete="CASCADE")
    )
    publication_id: Mapped[int | None] = mapped_column(
        ForeignKey("publications.id", ondelete="CASCADE")
    )
    google_event_id: Mapped[str] = mapped_column(String(255))
    remote_etag: Mapped[str | None] = mapped_column(String(255))
    synced_at: Mapped[datetime | None] = mapped_column(UtcDateTime())

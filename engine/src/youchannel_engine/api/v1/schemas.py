"""Formas JSON da API v1 (snake_case, datas ISO 8601 em UTC; RN-09)."""

from __future__ import annotations

from datetime import datetime
from pathlib import PurePosixPath, PureWindowsPath
from typing import Any

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator


class ImportarRequest(BaseModel):
    paths: list[str] = Field(min_length=1, max_length=500)

    @field_validator("paths")
    @classmethod
    def _caminhos_absolutos(cls, caminhos: list[str]) -> list[str]:
        # O app envia caminhos absolutos (Windows ou POSIX, este último nos testes).
        for caminho in caminhos:
            absoluto = (
                PureWindowsPath(caminho).is_absolute() or PurePosixPath(caminho).is_absolute()
            )
            if not caminho.strip() or not absoluto:
                raise ValueError(f"caminho deve ser absoluto: {caminho!r}")
        return caminhos


class JobAceito(BaseModel):
    job_id: int


class ItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    source_path: str
    file_hash: str
    duration_ms: int | None
    width: int | None
    height: int | None
    state: str
    warnings: list[str]
    created_at: datetime
    approved_at: datetime | None
    scheduled_for: datetime | None


class ListaVideos(BaseModel):
    items: list[ItemOut]
    total: int
    limit: int
    offset: int


class JobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    item_id: int | None
    kind: str
    state: str
    progress: int
    attempts: int
    next_run_at: datetime | None
    error: str | None
    result: dict[str, Any] | None
    created_at: datetime
    updated_at: datetime
    # Job `publicar` de publicação cancelada: a Fila não oferece "Repetir" (R18-02).
    publicacao_cancelada: bool = False


class ListaJobs(BaseModel):
    items: list[JobOut]
    total: int
    limit: int
    offset: int


class TranscricaoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    language: str
    text: str


class LimitesOut(BaseModel):
    """Limites da rede (RN-04) para o contador da tela de revisão."""

    title_max: int | None
    description_max: int | None
    tags_total_max: int | None
    tag_max: int | None
    forbidden_chars: str
    hashtags_max: int | None
    mentions_max: int | None
    description_utf16: bool


class MetadadosOut(BaseModel):
    network: str
    title: str
    description: str
    hashtags: list[str]
    tags: list[str]
    adjusted: bool
    limits: LimitesOut | None
    # Impressão do texto, que a aprovação devolve em `text_fingerprints` (R12-48).
    fingerprint: str


class RedeSemMetadadosOut(BaseModel):
    """Rede da regra ainda sem metadados: a revisão abre um formulário vazio (FL-01)."""

    network: str
    limits: LimitesOut | None


class RevisaoOut(BaseModel):
    item: ItemOut
    transcript: TranscricaoOut | None
    metadata: list[MetadadosOut]
    # Só preenchido ao aprovar: redes da regra sem conta conectada, que não foram agendadas.
    networks_without_account: list[str] = []
    # Redes da regra de cross-posting vigente, na ordem da regra (base da sugestão de pico).
    rule_networks: list[str] = []
    # Só em item aprovado: redes da regra com metadados e conta conectada que ainda não têm
    # publicação (ação "Agendar nas redes que faltam", D4-2).
    networks_to_schedule: list[str] = []
    # Só em item em revisão: redes da regra sem metadados, para escrever à mão (FL-01).
    networks_without_metadata: list[RedeSemMetadadosOut] = []


class MetadadosIn(BaseModel):
    title: str = Field(min_length=1)
    description: str
    hashtags: list[str]
    tags: list[str]


class AprovarRequest(BaseModel):
    # Horário escolhido na revisão; precisa ter fuso (RN-09: tudo em UTC no motor).
    scheduled_for: AwareDatetime
    # Só ao aprovar: rede -> `fingerprint` do texto exibido. Ausente (cliente antigo), não confere.
    text_fingerprints: dict[str, str] | None = None


# Teto técnico do intervalo (7 dias): um número sem limite estoura a conta do horário.
INTERVALO_MAXIMO_ENTRE_REDES_MIN = 7 * 24 * 60


class RegraCrosspost(BaseModel):
    """Regra de cross-posting (RF-12): redes na ordem de publicação e intervalo entre elas."""

    model_config = ConfigDict(extra="forbid")

    networks: list[str] = Field(min_length=1)
    interval_minutes: int = Field(ge=0, le=INTERVALO_MAXIMO_ENTRE_REDES_MIN)

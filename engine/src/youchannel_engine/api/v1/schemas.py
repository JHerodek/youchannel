"""Formas JSON da API v1 (snake_case, datas ISO 8601 em UTC; RN-09)."""

from __future__ import annotations

from datetime import datetime
from pathlib import PurePosixPath, PureWindowsPath
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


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


class ListaJobs(BaseModel):
    items: list[JobOut]
    total: int
    limit: int
    offset: int

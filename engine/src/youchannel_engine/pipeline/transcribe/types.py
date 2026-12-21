"""Formas da transcrição e a interface do transcritor (injetável nos testes)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class Word:
    start: float
    end: float
    text: str


@dataclass(frozen=True, slots=True)
class Segment:
    start: float
    end: float
    text: str
    words: list[Word]


@dataclass(frozen=True, slots=True)
class TranscriptResult:
    language: str
    segments: list[Segment]


# (arquivo de vídeo, idioma fixo ou None para detectar) -> transcrição
Transcriber = Callable[[Path, str | None], TranscriptResult]


class ModelNotAvailableError(Exception):
    """O modelo do Whisper não está no disco. O download é feito nas Configurações."""


SEM_FALA_MSG = "vídeo sem fala detectável (sem áudio ou silencioso): nada a transcrever"

"""Adaptador do faster-whisper. Só lê o modelo do disco: nunca baixa (RN-01).

O download do modelo, com consentimento do usuário, é da tela de Configurações (F2-4-T04).
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from youchannel_engine.pipeline.edit.silence import tem_faixa_de_audio
from youchannel_engine.pipeline.transcribe.types import (
    SEM_FALA_MSG,
    ModelNotAvailableError,
    Segment,
    Transcriber,
    TranscriptResult,
    Word,
)

DEFAULT_MODEL = "small"
MODELS_DIRNAME = "models"

ModelFactory = Callable[[str], Any]


def model_dir(models_dir: Path, model_name: str) -> Path:
    return models_dir / f"faster-whisper-{model_name}"


def _load_faster_whisper(path: str) -> Any:
    from faster_whisper import WhisperModel

    # device="auto" usa a GPU NVIDIA se houver; local_files_only impede qualquer download.
    # int8: 0,899x a duração na CPU do runner, contra 1,538x no padrão (RNF-04, F2-2-T03).
    return WhisperModel(path, device="auto", compute_type="int8", local_files_only=True)


def make_whisper_transcriber(
    models_dir: Path,
    model_name: str = DEFAULT_MODEL,
    model_factory: ModelFactory = _load_faster_whisper,
    ffmpeg: str = "ffmpeg",
) -> Transcriber:
    lock = threading.Lock()
    cache: dict[str, Any] = {}

    def load() -> Any:
        with lock:
            if "model" not in cache:
                alvo = model_dir(models_dir, model_name)
                if not alvo.is_dir():
                    raise ModelNotAvailableError(
                        f"Modelo de transcrição '{model_name}' não encontrado em {alvo}. "
                        "Baixe-o nas Configurações."
                    )
                cache["model"] = model_factory(str(alvo))
            return cache["model"]

    def transcribe(video: Path, language: str | None) -> TranscriptResult:
        # O decode_audio do faster-whisper quebra com IndexError sem trilha de áudio:
        # checa o cabeçalho antes do modelo e falha com a mensagem de "sem fala".
        if video.is_file() and not tem_faixa_de_audio(video, ffmpeg):
            raise ValueError(SEM_FALA_MSG)
        model = load()
        segments, info = model.transcribe(str(video), language=language, word_timestamps=True)
        return TranscriptResult(
            language=str(info.language),
            segments=[
                Segment(
                    start=float(seg.start),
                    end=float(seg.end),
                    text=str(seg.text).strip(),
                    words=[
                        Word(float(w.start), float(w.end), str(w.word).strip())
                        for w in (seg.words or [])
                    ],
                )
                for seg in segments
            ],
        )

    return transcribe

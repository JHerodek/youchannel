"""Adaptador do faster-whisper. Só lê o modelo do disco: nunca baixa (RN-01).

O download do modelo, com consentimento do usuário, é da tela de Configurações (F2-4-T04).
"""

from __future__ import annotations

import logging
import re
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

# O large-v3 usa 128 faixas de mel, informadas só no preprocessor_config.json.
_REQUIRED_FILES = ("model.bin", "config.json", "tokenizer.json", "vocabulary.*")
# Erros do CTranslate2 quando há GPU NVIDIA mas o CUDA/cuBLAS/cuDNN não funciona.
_CUDA_ERROR = re.compile(r"cuda|cublas|cudnn", re.IGNORECASE)

logger = logging.getLogger(__name__)


def model_dir(models_dir: Path, model_name: str) -> Path:
    return models_dir / f"faster-whisper-{model_name}"


def is_model_complete(path: Path) -> bool:
    """A pasta tem todos os arquivos do modelo, nenhum vazio (download interrompido)."""
    required: tuple[str, ...] = _REQUIRED_FILES
    if path.name.endswith("large-v3"):
        required = (*required, "preprocessor_config.json")
    return all(any(f.stat().st_size > 0 for f in path.glob(nome)) for nome in required)


def _missing_model(model_name: str, path: Path) -> ModelNotAvailableError:
    return ModelNotAvailableError(
        f"Modelo de transcrição '{model_name}' não encontrado em {path}. Baixe-o nas Configurações."
    )


def _load_faster_whisper(path: str, device: str = "auto") -> Any:
    from faster_whisper import WhisperModel

    # device="auto" usa a GPU NVIDIA se houver; local_files_only impede qualquer download.
    # int8: 0,899x a duração na CPU do runner, contra 1,538x no padrão (RNF-04, F2-2-T03).
    return WhisperModel(path, device=device, compute_type="int8", local_files_only=True)


def _load_local_model(path: str, device: str = "auto") -> Any:
    """Confere os arquivos antes: sem eles o CTranslate2 só devolve um erro técnico."""
    pasta = Path(path)
    if not is_model_complete(pasta):
        raise _missing_model(pasta.name.removeprefix("faster-whisper-"), pasta)
    return _load_faster_whisper(path, device)


def _load_local_model_cpu(path: str) -> Any:
    return _load_local_model(path, device="cpu")


def make_whisper_transcriber(
    models_dir: Path,
    model_name: str = DEFAULT_MODEL,
    model_factory: ModelFactory = _load_local_model,
    ffmpeg: str = "ffmpeg",
    cpu_factory: ModelFactory = _load_local_model_cpu,
) -> Transcriber:
    lock = threading.Lock()
    cache: dict[str, Any] = {}

    def load() -> Any:
        with lock:
            if "model" not in cache:
                alvo = model_dir(models_dir, model_name)
                if not alvo.is_dir():
                    raise _missing_model(model_name, alvo)
                cache["model"] = cache.get("factory", model_factory)(str(alvo))
            return cache["model"]

    def run(video: Path, language: str | None) -> TranscriptResult:
        model = load()
        segments, info = model.transcribe(str(video), language=language, word_timestamps=True)
        return TranscriptResult(
            language=str(info.language),
            # `segments` é um gerador: a transcrição (e o erro da GPU) acontece aqui.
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

    def transcribe(video: Path, language: str | None) -> TranscriptResult:
        # O decode_audio do faster-whisper quebra com IndexError sem trilha de áudio:
        # checa o cabeçalho antes do modelo e falha com a mensagem de "sem fala".
        if video.is_file() and not tem_faixa_de_audio(video, ffmpeg):
            raise ValueError(SEM_FALA_MSG)
        try:
            return run(video, language)
        except RuntimeError as error:
            if "factory" in cache or not _CUDA_ERROR.search(str(error)):
                raise
            logger.warning("CUDA unavailable, falling back to CPU: %s", error)
            with lock:
                cache["factory"] = cpu_factory
                cache.pop("model", None)
            return run(video, language)

    return transcribe

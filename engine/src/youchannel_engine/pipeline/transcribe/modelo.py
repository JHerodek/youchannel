"""Job `baixar_modelo`: baixa um modelo do Whisper depois do consentimento do usuário (RF-22).

O download roda na fila (é pesado e demora), nunca na rota da API. Os testes injetam `baixar`.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from youchannel_engine.jobs.worker import Handler, JobContext
from youchannel_engine.pipeline.transcribe.whisper import model_dir
from youchannel_engine.settings_store import TRANSCRIPTION_MODELS

KIND_BAIXAR_MODELO = "baixar_modelo"

Baixador = Callable[[str, Path], None]


def _baixar_com_faster_whisper(nome: str, destino: Path) -> None:
    from faster_whisper.utils import download_model

    download_model(nome, output_dir=str(destino))


def criar_handler_baixar_modelo(models_dir: Path, baixar: Baixador | None = None) -> Handler:
    executa = baixar or _baixar_com_faster_whisper

    def baixar_modelo(ctx: JobContext) -> None:
        payload: Any = ctx.payload
        nome = payload.get("model") if isinstance(payload, dict) else None
        if nome not in TRANSCRIPTION_MODELS:
            raise ValueError(f"modelo de transcrição desconhecido: {nome!r}")
        destino = model_dir(models_dir, nome)
        ctx.report_progress(5)
        executa(nome, destino)
        ctx.report_progress(95)
        ctx.set_result({"model": nome, "path": str(destino)})

    return baixar_modelo

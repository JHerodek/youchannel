"""Substitutos locais da transcrição e do LLM, usados só com `YOUCHANNEL_FAKE_PIPELINE=1`.

Existem para o e2e rodar o fluxo real da fila sem Whisper e sem API. Nada aqui chama a rede.
"""

from __future__ import annotations

import json
from pathlib import Path

from youchannel_engine.pipeline.transcribe.types import Segment, TranscriptResult

TEXTO_FALSO = "Esta é uma transcrição de teste para o fluxo de revisão."


def transcritor_falso(_video: Path, _idioma: str | None) -> TranscriptResult:
    return TranscriptResult(
        language="pt",
        segments=[Segment(start=0.0, end=2.0, text=TEXTO_FALSO, words=[])],
    )


class LLMFalso:
    """Devolve um JSON válido e determinístico, no formato que `interpreta_resposta` aceita."""

    def complete(self, system: str, user: str) -> str:
        return json.dumps(
            {
                "title": "Título gerado de teste",
                "description": "Descrição gerada de teste.",
                "hashtags": ["#teste"],
                "tags": ["teste", "revisao"],
            }
        )

"""Regressão do RNF-04 (F2-2-T03): o modelo do Whisper carrega com compute_type int8.

Com o padrão, a transcrição na CPU do runner Windows deu 1,538x a duração (meta <= 1x);
com int8 deu 0,899x. Este teste impede que a configuração volte ao padrão sem aviso.
"""

from __future__ import annotations

from typing import Any

import pytest

from youchannel_engine.pipeline.transcribe import whisper


def test_rnf04_modelo_carrega_com_int8(monkeypatch: pytest.MonkeyPatch) -> None:
    chamadas: list[dict[str, Any]] = []

    class ModeloFalso:
        def __init__(self, caminho: str, **kwargs: Any) -> None:
            chamadas.append({"caminho": caminho, **kwargs})

    import faster_whisper

    monkeypatch.setattr(faster_whisper, "WhisperModel", ModeloFalso)

    whisper._load_faster_whisper("modelo-de-teste")

    assert chamadas == [
        {
            "caminho": "modelo-de-teste",
            "device": "auto",
            "compute_type": "int8",
            "local_files_only": True,
        }
    ]

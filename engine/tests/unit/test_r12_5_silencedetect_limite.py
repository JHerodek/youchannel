"""R12-5: o `silencedetect` lê o arquivo inteiro, então o limite cresce com a duração."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest

from youchannel_engine.pipeline.edit import silence


@pytest.mark.parametrize(
    ("cabecalho", "duracao_s"), [("00:00:30.00", 30.0), ("08:00:00.00", 8 * 3600.0)]
)
def test_r12_5_limite_da_deteccao_e_proporcional_a_duracao(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, cabecalho: str, duracao_s: float
) -> None:
    limites: list[float] = []

    def falso(comando: list[str], **opcoes: Any) -> Any:
        if "-af" in comando:
            limites.append(opcoes["timeout"])
        saida = f"Duration: {cabecalho}\nStream #0:0: Audio: aac\n"
        return subprocess.CompletedProcess(comando, 0, "", saida)

    monkeypatch.setattr(subprocess, "run", falso)

    silence.detectar_silencios(tmp_path / "bruto.mp4", -30.0, 0.5)

    assert limites == [silence.limite_do_corte(duracao_s)]

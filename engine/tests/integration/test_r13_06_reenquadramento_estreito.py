"""R13-06: fonte mais estreita que 9:16 (tela de celular) é recortada na altura, sem achatar."""

from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np
import pytest

from youchannel_engine.pipeline.edit.reframe import reenquadrar

LADO = 400


def _fonte_com_quadrado(caminho: Path, largura: int, altura: int) -> Path:
    """Fundo preto com um quadrado branco no centro."""
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-i", f"color=c=black:size={largura}x{altura}:rate=5:duration=2",
            "-vf",
            f"drawbox=x=(iw-{LADO})/2:y=(ih-{LADO})/2:w={LADO}:h={LADO}:color=white:t=fill",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(caminho),
        ],
        check=True,
        timeout=120,
    )  # fmt: skip
    return caminho


def _dimensoes(video: Path) -> tuple[int, int]:
    saida = subprocess.run(
        [
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=width,height", "-of", "csv=p=0", str(video),
        ],
        check=True, timeout=60, capture_output=True, text=True,
    )  # fmt: skip
    largura, altura = saida.stdout.strip().split(",")
    return int(largura), int(altura)


def _caixa_branca(video: Path) -> tuple[int, int]:
    """Largura e altura, em px, da área clara do primeiro quadro 1080×1920."""
    bruto = subprocess.run(
        [
            "ffmpeg", "-v", "error", "-i", str(video), "-frames:v", "1",
            "-f", "rawvideo", "-pix_fmt", "gray", "-",
        ],
        check=True,
        timeout=60,
        capture_output=True,
    ).stdout  # fmt: skip
    quadro = np.frombuffer(bruto, dtype=np.uint8).reshape(1920, 1080)
    linhas, colunas = np.nonzero(quadro > 128)
    return int(colunas.max() - colunas.min() + 1), int(linhas.max() - linhas.min() + 1)


@pytest.mark.parametrize(("largura", "altura"), [(1080, 2340), (640, 2000)])
def test_r13_06_fonte_estreita_sai_9x16_sem_deformar(
    tmp_path: Path, largura: int, altura: int
) -> None:
    origem = _fonte_com_quadrado(tmp_path / "tela.mp4", largura, altura)
    destino = tmp_path / "vertical.mp4"

    reenquadrar(origem, destino)

    assert _dimensoes(destino) == (1080, 1920)
    caixa_w, caixa_h = _caixa_branca(destino)
    esperado = LADO * 1080 / largura
    assert caixa_w == pytest.approx(esperado, abs=4)
    assert caixa_h == pytest.approx(esperado, abs=4)

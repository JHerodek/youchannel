"""R10-8: vídeo com rotação nos metadados (celular) não perde conteúdo no reenquadramento."""

from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np
import pytest

from youchannel_engine.pipeline.edit.reframe import le_cabecalho, reenquadrar


def _video_girado(pasta: Path, graus: int) -> Path:
    """Grava 640×360 e marca a rotação na display matrix, como um celular em pé."""
    deitado = pasta / "deitado.mp4"
    girado = pasta / f"girado{graus}.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-i", "testsrc=size=640x360:rate=10:duration=2",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", str(deitado),
        ],
        check=True,
        timeout=120,
    )  # fmt: skip
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error", "-display_rotation", str(graus),
            "-i", str(deitado), "-c", "copy", str(girado),
        ],
        check=True,
        timeout=120,
    )  # fmt: skip
    return girado


def _primeiro_quadro(video: Path) -> np.ndarray:
    """Primeiro quadro como o FFmpeg o exibe (já girado), reduzido para 90×160."""
    bruto = subprocess.run(
        [
            "ffmpeg", "-v", "error", "-i", str(video), "-frames:v", "1",
            "-vf", "scale=90:160", "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
        ],
        check=True,
        timeout=120,
        capture_output=True,
    ).stdout  # fmt: skip
    return np.frombuffer(bruto, dtype=np.uint8).reshape(160, 90, 3).astype(float)


@pytest.mark.parametrize("graus", [90, -90])
def test_r10_8_video_com_rotacao_vira_9x16_com_o_conteudo_inteiro(
    tmp_path: Path, graus: int
) -> None:
    origem = _video_girado(tmp_path, graus)
    destino = tmp_path / "vertical.mp4"

    numeros = reenquadrar(origem, destino)

    assert (numeros.largura_fonte, numeros.altura_fonte) == (360, 640)
    assert numeros.recorte_w == 360
    saida = le_cabecalho(destino)
    assert (saida.largura, saida.altura) == (1080, 1920)
    diferenca = np.abs(_primeiro_quadro(destino) - _primeiro_quadro(origem)).mean()
    assert diferenca < 10


def test_r10_8_video_com_rotacao_de_180_mantem_as_dimensoes(tmp_path: Path) -> None:
    cabecalho = le_cabecalho(_video_girado(tmp_path, 180))

    assert (cabecalho.largura, cabecalho.altura) == (640, 360)

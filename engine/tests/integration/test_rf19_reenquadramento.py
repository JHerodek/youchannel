"""Reenquadramento 16:9 → 9:16 (RF-19) com vídeo sintético 1920×1080 e um rosto desenhado.

O rosto (elipse com olhos) anda da esquerda para a direita em 10 s. Não há mídia real no repositório
e nada chama rede: o modelo do MediaPipe é o empacotado no motor.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np
import pytest

from youchannel_engine.pipeline.edit.reframe import (
    ALVO_ALTURA,
    ALVO_LARGURA,
    _amostra_rostos,
    le_cabecalho,
    reenquadrar,
)
from youchannel_engine.pipeline.edit.reframe import MODELO_ROSTO as MODELO

LARGURA, ALTURA = 1920, 1080
QUADROS = 100  # 10 s a 10 fps
FAIXA_CENTRAL = (0.25, 0.75)
MINIMO_NA_FAIXA = 0.9


def _quadro(indice: int) -> np.ndarray:
    cx = 300 + (LARGURA - 600) * indice / (QUADROS - 1)
    cy, rx, ry = 520.0, 220.0, 280.0
    y, x = np.mgrid[0:ALTURA, 0:LARGURA]
    imagem = np.empty((ALTURA, LARGURA, 3), dtype=np.uint8)
    imagem[:] = (120, 150, 200)
    rosto = ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 <= 1.0
    imagem[rosto] = (224, 172, 140)
    for olho in (cx - 90, cx + 90):
        mascara = (x - olho) ** 2 + (y - (cy - 60)) ** 2 <= 22**2
        imagem[mascara] = (30, 30, 30)
    return imagem


def _video_com_rosto_que_anda(caminho: Path, ffmpeg: str = "ffmpeg") -> Path:
    processo = subprocess.Popen(
        [
            ffmpeg, "-y", "-v", "error",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{LARGURA}x{ALTURA}", "-r", "10",
            "-i", "-",
            "-f", "lavfi", "-t", "10", "-i", "sine=frequency=440",
            "-map", "0:v", "-map", "1:a", "-c:v", "mpeg4", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-shortest", str(caminho),
        ],
        stdin=subprocess.PIPE,
    )  # fmt: skip
    assert processo.stdin is not None
    for indice in range(QUADROS):
        processo.stdin.write(_quadro(indice).tobytes())
    processo.stdin.close()
    assert processo.wait(timeout=300) == 0
    return caminho


def _dimensoes(caminho: Path) -> tuple[int, int]:
    saida = subprocess.run(
        [
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=width,height", "-of", "csv=p=0", str(caminho),
        ],
        check=True, timeout=60, capture_output=True, text=True,
    )  # fmt: skip
    largura, altura = saida.stdout.strip().split(",")
    return int(largura), int(altura)


def _x_no_instante(trajetoria: list[tuple[float, float]], instante: float) -> float:
    """x do recorte em `instante`, interpolado linearmente como o FFmpeg faz."""
    if instante <= trajetoria[0][0]:
        return trajetoria[0][1]
    for (t0, x0), (t1, x1) in zip(trajetoria, trajetoria[1:], strict=False):
        if instante <= t1:
            return x0 + (x1 - x0) * (instante - t0) / (t1 - t0) if t1 > t0 else x1
    return trajetoria[-1][1]


@pytest.mark.skipif(not MODELO.exists(), reason="modelo do MediaPipe ausente")
def test_rf19_rosto_na_faixa_central_90pct(tmp_path: Path) -> None:
    """Mede a trajetória do recorte sobre o rosto do bruto.

    Detectar o rosto no próprio 9:16 não serve: com o rosto grande no quadro, o detector deixa de
    achá-lo em metade dos quadros (medido). Por isso a posição do rosto vem do bruto, onde ele é
    achado em todos os quadros, e é convertida para a coordenada do recorte pelo `x` que o
    FFmpeg recebeu. Quadro sem rosto no bruto conta como fora da faixa.
    """
    video = _video_com_rosto_que_anda(tmp_path / "bruto.mp4")
    tamanho_bruto = video.stat().st_size
    destino = tmp_path / "9x16.mp4"

    numeros = reenquadrar(video, destino)

    assert _dimensoes(destino) == (ALVO_LARGURA, ALVO_ALTURA)
    amostras = _amostra_rostos(video, "ffmpeg", 1.0, le_cabecalho(video))
    na_faixa = 0
    for instante, centro in amostras:
        if centro is None:
            continue
        posicao = centro * numeros.largura_fonte - _x_no_instante(numeros.trajetoria, instante)
        posicao /= numeros.recorte_w
        if FAIXA_CENTRAL[0] <= posicao <= FAIXA_CENTRAL[1]:
            na_faixa += 1
    assert na_faixa / len(amostras) >= MINIMO_NA_FAIXA
    assert video.stat().st_size == tamanho_bruto  # o bruto não muda (RN-05)

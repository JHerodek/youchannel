"""R17-08: saída sempre em yuv420p e recorte 9:16 respeitando a proporção de pixel (SAR)."""

from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np
import pytest

from youchannel_engine.pipeline.edit.captions import Bloco, Palavra, queima_legendas
from youchannel_engine.pipeline.edit.reframe import reenquadrar
from youchannel_engine.pipeline.edit.silence import cortar_silencios

BLOCOS = [Bloco(0.2, 1.5, (Palavra(0.2, 1.5, "um"),))]
FORMATOS = ["yuv420p10le", "yuv444p"]
# Caixa gravada de 300×400 com SAR 4:3: na exibição é um quadrado de 400×400.
CAIXA_W, CAIXA_H = 300, 400


def _video(caminho: Path, formato: str, tamanho: str = "640x360") -> Path:
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-i", f"testsrc=size={tamanho}:rate=10:duration=2",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", formato,
            "-c:a", "aac", "-shortest", str(caminho),
        ],
        check=True, timeout=120, capture_output=True, stdin=subprocess.DEVNULL,
    )  # fmt: skip
    return caminho


def _fonte_anamorfica(caminho: Path) -> Path:
    """1440×1080 com SAR 4:3 (exibe 1920×1080), com um quadrado branco no centro."""
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-i", "color=c=black:size=1440x1080:rate=5:duration=2",
            "-vf",
            f"drawbox=x=(iw-{CAIXA_W})/2:y=(ih-{CAIXA_H})/2:w={CAIXA_W}:h={CAIXA_H}"
            ":color=white:t=fill,setsar=4/3",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(caminho),
        ],
        check=True, timeout=120, capture_output=True, stdin=subprocess.DEVNULL,
    )  # fmt: skip
    return caminho


def _faixa_de_video(video: Path, campos: str) -> str:
    saida = subprocess.run(
        [
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries", f"stream={campos}", "-of", "csv=p=0", str(video),
        ],
        check=True, timeout=60, capture_output=True, text=True,
    )  # fmt: skip
    return saida.stdout.strip()


def _caixa_branca(video: Path) -> tuple[int, int]:
    bruto = subprocess.run(
        [
            "ffmpeg", "-v", "error", "-i", str(video), "-frames:v", "1",
            "-f", "rawvideo", "-pix_fmt", "gray", "-",
        ],
        check=True, timeout=60, capture_output=True,
    ).stdout  # fmt: skip
    quadro = np.frombuffer(bruto, dtype=np.uint8).reshape(1920, 1080)
    linhas, colunas = np.nonzero(quadro > 128)
    return int(colunas.max() - colunas.min() + 1), int(linhas.max() - linhas.min() + 1)


@pytest.mark.parametrize("formato", FORMATOS)
def test_r17_08_corte_de_silencio_sai_yuv420p(tmp_path: Path, formato: str) -> None:
    destino = tmp_path / "cortado.mp4"

    cortar_silencios(_video(tmp_path / "bruto.mp4", formato), [(0.0, 1.0)], destino, tem_video=True)

    assert _faixa_de_video(destino, "pix_fmt") == "yuv420p"


@pytest.mark.parametrize("formato", FORMATOS)
def test_r17_08_reenquadramento_sai_yuv420p(tmp_path: Path, formato: str) -> None:
    destino = tmp_path / "vertical.mp4"

    reenquadrar(_video(tmp_path / "bruto.mp4", formato), destino)

    assert _faixa_de_video(destino, "pix_fmt") == "yuv420p"


@pytest.mark.parametrize(
    ("formato", "tamanho"), [(f, "640x360") for f in FORMATOS] + [("yuv444p", "321x241")]
)
def test_r17_08_legendas_saem_yuv420p(tmp_path: Path, formato: str, tamanho: str) -> None:
    destino = tmp_path / "legendado.mp4"

    queima_legendas(_video(tmp_path / "bruto.mp4", formato, tamanho), BLOCOS, destino)

    assert _faixa_de_video(destino, "pix_fmt") == "yuv420p"


def test_r17_08_fonte_anamorfica_mantem_o_quadrado(tmp_path: Path) -> None:
    destino = tmp_path / "vertical.mp4"

    numeros = reenquadrar(_fonte_anamorfica(tmp_path / "bruto.mp4"), destino)

    assert (numeros.largura_fonte, numeros.altura_fonte) == (1920, 1080)
    assert _faixa_de_video(destino, "width,height,sample_aspect_ratio") == "1080,1920,1:1"
    caixa_w, caixa_h = _caixa_branca(destino)
    esperado = CAIXA_H * 1920 / 1080
    assert caixa_w == pytest.approx(esperado, abs=6)
    assert caixa_h == pytest.approx(esperado, abs=6)


def test_r17_08_fonte_anamorfica_girada_mantem_o_quadrado(tmp_path: Path) -> None:
    deitado = _fonte_anamorfica(tmp_path / "deitado.mp4")
    girado = tmp_path / "girado.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error", "-display_rotation", "90",
            "-i", str(deitado), "-c", "copy", str(girado),
        ],
        check=True, timeout=120, capture_output=True, stdin=subprocess.DEVNULL,
    )  # fmt: skip
    destino = tmp_path / "vertical.mp4"

    reenquadrar(girado, destino)

    # Girado, exibe 810×1440 (9:16) e o quadrado tem lado 300: vira 400 em 1080×1920.
    caixa_w, caixa_h = _caixa_branca(destino)
    assert caixa_w == pytest.approx(400, abs=6)
    assert caixa_h == pytest.approx(400, abs=6)

"""R14-01: vídeo com largura ou altura ímpar não faz o corte nem as legendas falharem.

O libx264 em yuv420p recusa dimensão ímpar; a saída perde no máximo 1 px por eixo.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from youchannel_engine.pipeline.edit.captions import Bloco, Palavra, queima_legendas
from youchannel_engine.pipeline.edit.silence import cortar_silencios

BLOCOS = [Bloco(0.2, 1.5, (Palavra(0.2, 1.5, "um"),))]
TAMANHOS = [("321x241", "320x240"), ("321x240", "320x240"), ("320x241", "320x240")]


def _video(caminho: Path, tamanho: str) -> Path:
    """WebM VP9 yuv420p: tom de 1 s, silêncio de 2 s, tom de 1 s."""
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-i", f"testsrc=size={tamanho}:rate=10:duration=4",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=4",
            "-af", "volume=0:enable='between(t,1,3)'",
            "-c:v", "libvpx-vp9", "-pix_fmt", "yuv420p", "-deadline", "realtime",
            "-c:a", "libopus", str(caminho),
        ],
        check=True, timeout=120, capture_output=True,
    )  # fmt: skip
    return caminho


def _dimensoes(caminho: Path) -> str:
    saida = subprocess.run(
        [
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=width,height", "-of", "csv=s=x:p=0", str(caminho),
        ],
        check=True, timeout=60, capture_output=True, text=True,
    )  # fmt: skip
    return saida.stdout.strip()


@pytest.mark.parametrize(("entrada", "esperado"), TAMANHOS)
def test_r14_01_corte_de_silencio_com_dimensao_impar(
    tmp_path: Path, entrada: str, esperado: str
) -> None:
    video = _video(tmp_path / "bruto.webm", entrada)
    destino = tmp_path / "cortado.mp4"

    cortar_silencios(video, [(0.0, 1.0), (3.0, 4.0)], destino, tem_video=True)

    assert _dimensoes(destino) == esperado


@pytest.mark.parametrize(("entrada", "esperado"), TAMANHOS)
def test_r14_01_queima_de_legenda_com_dimensao_impar(
    tmp_path: Path, entrada: str, esperado: str
) -> None:
    video = _video(tmp_path / "bruto.webm", entrada)
    destino = tmp_path / "legendado.mp4"

    queima_legendas(video, BLOCOS, destino)

    assert _dimensoes(destino) == esperado
    assert not list(tmp_path.glob("*.ass"))

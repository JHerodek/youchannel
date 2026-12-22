"""R13-09: áudio que o MP4 não aceita por cópia vira AAC ao queimar as legendas.

Vídeos sintéticos de 2 s gerados pelo FFmpeg. Sem rede, sem Whisper.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from youchannel_engine.pipeline.edit.captions import Bloco, Palavra, queima_legendas

BLOCOS = [Bloco(0.2, 1.5, (Palavra(0.2, 1.5, "oi"),))]


def _video(caminho: Path, *codecs_de_audio: str) -> Path:
    comando = ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc=s=320x240:d=2:r=10"]
    for _ in codecs_de_audio:
        comando += ["-f", "lavfi", "-i", "sine=frequency=440:duration=2:sample_rate=44100"]
    comando += ["-map", "0:v"]
    for indice, codec in enumerate(codecs_de_audio):
        comando += ["-map", f"{indice + 1}:a", f"-c:a:{indice}", codec]
    comando += ["-c:v", "mpeg4", "-pix_fmt", "yuv420p", str(caminho)]
    subprocess.run(comando, check=True, timeout=120, capture_output=True)
    return caminho


def _codecs_de_audio(video: Path) -> list[str]:
    saida = subprocess.run(
        [
            "ffprobe", "-v", "error", "-select_streams", "a",
            "-show_entries", "stream=codec_name", "-of", "csv=p=0", str(video),
        ],
        check=True, timeout=60, capture_output=True, text=True,
    )  # fmt: skip
    return saida.stdout.split()


@pytest.mark.parametrize(
    ("nome", "codec"), [("bruto.wmv", "wmav2"), ("bruto.avi", "adpcm_ima_wav")]
)
def test_r13_09_audio_incompativel_com_mp4_vira_aac(tmp_path: Path, nome: str, codec: str) -> None:
    video = _video(tmp_path / nome, codec)
    assert _codecs_de_audio(video) == [codec]
    destino = tmp_path / "saida" / "legendado.mp4"

    queima_legendas(video, BLOCOS, destino)

    assert _codecs_de_audio(destino) == ["aac"]


@pytest.mark.parametrize(
    ("nome", "codec", "esperado"),
    [("bruto.mp4", "libmp3lame", "mp3"), ("bruto.mov", "pcm_s16le", "pcm_s16le")],
)
def test_r13_09_audio_compativel_continua_copiado(
    tmp_path: Path, nome: str, codec: str, esperado: str
) -> None:
    video = _video(tmp_path / nome, codec)
    destino = tmp_path / "saida" / "legendado.mp4"

    queima_legendas(video, BLOCOS, destino)

    assert _codecs_de_audio(destino) == [esperado]


def test_r13_09_so_a_faixa_incompativel_e_convertida(tmp_path: Path) -> None:
    video = _video(tmp_path / "bruto.avi", "libmp3lame", "adpcm_ima_wav")
    destino = tmp_path / "saida" / "legendado.mp4"

    queima_legendas(video, BLOCOS, destino)

    assert _codecs_de_audio(destino) == ["mp3", "aac"]

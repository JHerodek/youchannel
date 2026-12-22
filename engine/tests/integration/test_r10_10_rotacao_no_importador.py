"""R10-10 (RN-13): o importador grava as dimensões do quadro já girado."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from youchannel_engine.pipeline.importer.probe import probe_media


def _video(pasta: Path, graus: int) -> Path:
    deitado = pasta / "deitado.mp4"
    girado = pasta / f"girado{graus}.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-i", "testsrc=size=640x360:rate=10:duration=1",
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


@pytest.mark.parametrize(
    ("graus", "esperado"),
    [(90, (360, 640)), (-90, (360, 640)), (180, (640, 360))],
)
def test_r10_10_importador_considera_a_rotacao(
    tmp_path: Path, graus: int, esperado: tuple[int, int]
) -> None:
    info = probe_media(_video(tmp_path, graus))

    assert (info.width, info.height) == esperado

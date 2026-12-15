"""Script que baixa o FFmpeg para o build do instalador (RP-03). Sem rede nos testes."""

from __future__ import annotations

import hashlib
import importlib.util
import zipfile
from pathlib import Path
from types import ModuleType

import pytest

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "fetch-ffmpeg.py"


def _carregar() -> ModuleType:
    spec = importlib.util.spec_from_file_location("fetch_ffmpeg", SCRIPT)
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


ffmpeg = _carregar()


def _zip_de_teste(tmp_path: Path, com_licenca: bool = True) -> Path:
    caminho = tmp_path / "ffmpeg.zip"
    with zipfile.ZipFile(caminho, "w") as zf:
        zf.writestr("ffmpeg-build/bin/ffmpeg.exe", b"ffmpeg")
        zf.writestr("ffmpeg-build/bin/ffprobe.exe", b"ffprobe")
        zf.writestr("ffmpeg-build/bin/ffplay.exe", b"nao-usado")
        zf.writestr("ffmpeg-build/bin/avcodec-62.dll", b"dll")
        if com_licenca:
            zf.writestr("ffmpeg-build/LICENSE.txt", b"GPL")
    return caminho


def test_rp03_instala_executaveis_dlls_e_licenca(tmp_path: Path) -> None:
    destino = tmp_path / "ffmpeg"

    ffmpeg.instalar_de_zip(_zip_de_teste(tmp_path), destino)

    assert sorted(p.name for p in destino.iterdir()) == [
        "LICENSE.txt",
        "avcodec-62.dll",
        "ffmpeg.exe",
        "ffprobe.exe",
    ]
    assert (destino / "ffmpeg.exe").read_bytes() == b"ffmpeg"


def test_rp03_zip_sem_ffprobe_falha(tmp_path: Path) -> None:
    caminho = tmp_path / "ruim.zip"
    with zipfile.ZipFile(caminho, "w") as zf:
        zf.writestr("bin/ffmpeg.exe", b"x")

    with pytest.raises(ffmpeg.FfmpegError, match="ffprobe.exe"):
        ffmpeg.instalar_de_zip(caminho, tmp_path / "ffmpeg")


def test_rp03_sha256_errado_nao_instala(tmp_path: Path) -> None:
    zip_path = _zip_de_teste(tmp_path)

    with pytest.raises(ffmpeg.FfmpegError, match="SHA-256"):
        ffmpeg.verificar_sha256(zip_path, "0" * 64)


def test_rp03_sha256_certo_passa(tmp_path: Path) -> None:
    zip_path = _zip_de_teste(tmp_path)
    esperado = hashlib.sha256(zip_path.read_bytes()).hexdigest()

    ffmpeg.verificar_sha256(zip_path, esperado)


def test_rp03_sem_hash_nao_baixa_nada(tmp_path: Path) -> None:
    with pytest.raises(ffmpeg.FfmpegError, match="--sha256"):
        ffmpeg.baixar_e_instalar("https://exemplo.invalid/ffmpeg.zip", "", tmp_path / "ffmpeg")

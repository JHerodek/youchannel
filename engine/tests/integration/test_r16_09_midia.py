"""R16-09: vídeo curto no 9:16 e stdin do FFmpeg/ffprobe isolado do stdin do motor."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from youchannel_engine.pipeline.edit import captions, silence
from youchannel_engine.pipeline.edit.captions import Bloco, queima_legendas
from youchannel_engine.pipeline.edit.reframe import le_dimensoes, reenquadrar
from youchannel_engine.pipeline.importer.probe import probe_media
from youchannel_engine.pipeline.thumbnails import capa


def _video(caminho: Path, duracao: float) -> Path:
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-i", f"testsrc=size=640x360:rate=30:duration={duracao}",
            "-f", "lavfi", "-i", f"sine=frequency=440:duration={duracao}",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-shortest", str(caminho),
        ],
        check=True, timeout=120, stdin=subprocess.DEVNULL,
    )  # fmt: skip
    return caminho


def test_r16_09_video_curto_usa_recorte_central(tmp_path: Path) -> None:
    origem = _video(tmp_path / "curto.mp4", 0.2)
    destino = tmp_path / "vertical.mp4"

    resultado = reenquadrar(origem, destino)

    # Sem rosto e com recorte central. A contagem de amostras não é afirmada: o `fps` do
    # FFmpeg emite ou não um quadro em t=0 num clipe de 0,2 s, conforme a versão
    # (Linux 6.1: 0 amostras; Windows, build novo: 1).
    assert resultado.com_rosto == 0
    centro = (resultado.largura_fonte - resultado.recorte_w) / 2
    assert resultado.trajetoria == [(0.0, centro)]
    assert le_dimensoes(destino) == (1080, 1920)


def _reenquadra(video: Path, pasta: Path) -> None:
    reenquadrar(video, pasta / "vertical.mp4")


def _queima(video: Path, pasta: Path) -> None:
    queima_legendas(video, [Bloco(0.0, 1.0, ())], pasta / "legendado.mp4")


def _detecta(video: Path, pasta: Path) -> None:
    silence.detectar_silencios(video, -30.0, 0.5)


def _tem_audio(video: Path, pasta: Path) -> None:
    silence.tem_faixa_de_audio(video)


def _duracao_sem_cabecalho(video: Path, pasta: Path) -> None:
    silence.le_duracao(video, "")


def _corta(video: Path, pasta: Path) -> None:
    silence.cortar_silencios(video, [(0.0, 1.0)], pasta / "cortado.mp4", True)


def _thumbnails(video: Path, pasta: Path) -> None:
    capa.le_duracao_do_video(video, 1.0)
    quadro = pasta / "quadro.jpg"
    capa.extrai_quadro(video, 0.5, quadro)
    capa.gera_capa(quadro, "Título", pasta / "capa.jpg")


def _sonda(video: Path, pasta: Path) -> None:
    probe_media(video)


def _codecs(video: Path, pasta: Path) -> None:
    captions._codecs_de_audio(video, "ffmpeg")


@pytest.fixture
def stdins(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[tuple[str, Any]]]:
    """(programa, stdin) de cada processo aberto; `subprocess.run` também passa pelo `Popen`."""
    abertos: list[tuple[str, Any]] = []
    original = subprocess.Popen.__init__

    def espiao(self: Any, args: Any, *posicionais: Any, **opcoes: Any) -> None:
        abertos.append((Path(args[0]).name, opcoes.get("stdin")))
        original(self, args, *posicionais, **opcoes)

    monkeypatch.setattr(subprocess.Popen, "__init__", espiao)
    yield abertos


@pytest.mark.parametrize(
    "operacao",
    [
        _reenquadra,
        _queima,
        _codecs,
        _detecta,
        _tem_audio,
        _duracao_sem_cabecalho,
        _corta,
        _thumbnails,
        _sonda,
    ],
)
def test_r16_09_midia_nao_herda_o_stdin_do_motor(
    tmp_path: Path,
    stdins: list[tuple[str, Any]],
    operacao: Callable[[Path, Path], None],
) -> None:
    video = _video(tmp_path / "video.mp4", 2.0)
    stdins.clear()  # a geração da fixture não conta

    operacao(video, tmp_path)

    midia = [(nome, entrada) for nome, entrada in stdins if nome.startswith(("ffmpeg", "ffprobe"))]
    assert midia
    assert [par for par in midia if par[1] != subprocess.DEVNULL] == []


@pytest.fixture
def stdin_em_pipe() -> Iterator[None]:
    """Põe no descritor 0 um pipe aberto e calado, como o que o Electron mantém com o motor."""
    leitura, escrita = os.pipe()
    original = os.dup(0)
    os.dup2(leitura, 0)
    try:
        yield
    finally:
        os.dup2(original, 0)
        for descritor in (original, leitura, escrita):
            os.close(descritor)


@pytest.mark.skipif(sys.platform == "win32", reason="o ffprobe de teste é um script sh")
def test_r16_09_importacao_real_conclui_com_stdin_em_pipe(
    tmp_path: Path, stdin_em_pipe: None
) -> None:
    video = _video(tmp_path / "video.mp4", 2.0)
    real = shutil.which("ffprobe")
    assert real is not None
    # Lê o stdin antes do ffprobe real: se herdar o pipe do motor, fica preso nele.
    ffprobe = tmp_path / "ffprobe"
    ffprobe.write_text(f'#!/bin/sh\ncat >/dev/null\nexec "{real}" "$@"\n', encoding="utf-8")
    ffprobe.chmod(0o755)

    info = probe_media(video, ffprobe=str(ffprobe), timeout=15)

    assert info.duration_ms == pytest.approx(2000, abs=200)

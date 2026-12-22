"""Regressão R17-06: texto e imagem têm "faixa de vídeo" no ffprobe e viravam item (RF-01).

Mídia gerada na hora pelo FFmpeg; nada de arquivo real no repositório (testing.md).
"""

from __future__ import annotations

import subprocess
from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import Item
from youchannel_engine.db.session import create_sqlite_engine, database_path
from youchannel_engine.pipeline.importer.importar import importar_caminhos
from youchannel_engine.pipeline.importer.messages import MOTIVO_SEM_FAIXA_DE_VIDEO
from youchannel_engine.pipeline.importer.probe import probe_media


def _ffmpeg(*argumentos: str) -> None:
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", *argumentos], check=True, timeout=120, capture_output=True
    )


def _texto_longo(caminho: Path) -> None:
    caminho.write_text("linha de texto qualquer para o teste\n" * 500, encoding="utf-8")


def _imagem(caminho: Path) -> None:
    _ffmpeg("-f", "lavfi", "-i", "color=c=red:s=64x64", "-frames:v", "1", str(caminho))


def _svg(caminho: Path) -> None:
    caminho.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64">'
        '<rect width="64" height="64"/></svg>',
        encoding="utf-8",
    )


def _video(caminho: Path) -> None:
    _ffmpeg(
        "-f",
        "lavfi",
        "-i",
        "testsrc=size=160x120:rate=10:duration=2",
        "-f",
        "lavfi",
        "-i",
        "sine=frequency=440:duration=2",
        "-c:v",
        "mpeg4",
        "-c:a",
        "aac",
        "-pix_fmt",
        "yuv420p",
        str(caminho),
    )


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    migrate_database(tmp_path / "dados")
    eng = create_sqlite_engine(database_path(tmp_path / "dados"))
    yield eng
    eng.dispose()


@pytest.mark.parametrize(
    "nome",
    [
        "notas.txt",
        "foto.jpg",
        "foto.png",
        "foto.webp",
        "anima.gif",
        "desenho.svg",
        "anima.apng",
        "icone.ico",
        "foto.avif",
    ],
)
def test_rf01_r17_06_texto_e_imagem_sao_ignorados(
    engine: Engine, tmp_path: Path, nome: str
) -> None:
    arquivo = tmp_path / nome
    if arquivo.suffix == ".txt":
        _texto_longo(arquivo)
    elif arquivo.suffix == ".svg":
        _svg(arquivo)
    else:
        _imagem(arquivo)

    resultado = importar_caminhos(engine, [str(arquivo)], probe_media)

    assert resultado.item_ids == []
    assert [(i.caminho, i.motivo) for i in resultado.ignorados] == [
        (str(arquivo), MOTIVO_SEM_FAIXA_DE_VIDEO)
    ]
    with Session(engine) as session:
        assert session.scalars(select(Item)).all() == []


@pytest.mark.parametrize("nome", ["v.mp4", "v.mov", "v.mkv", "v.webm", "v.avi", "v.ts"])
def test_rn13_r17_06_video_real_continua_aceito(engine: Engine, tmp_path: Path, nome: str) -> None:
    arquivo = tmp_path / nome
    if arquivo.suffix == ".webm":
        _ffmpeg("-f", "lavfi", "-i", "testsrc=size=160x120:rate=10:duration=1", str(arquivo))
    else:
        _video(arquivo)

    resultado = importar_caminhos(engine, [str(arquivo)], probe_media)

    assert len(resultado.item_ids) == 1
    assert resultado.ignorados == []

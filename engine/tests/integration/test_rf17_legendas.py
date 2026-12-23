"""Legendas queimadas (RF-17), verificadas por quadro extraído em tempo conhecido.

Vídeo sintético 1080×1920 preto de 4 s, palavras com tempo conhecido. Sem rede, sem Whisper.
"""

from __future__ import annotations

import subprocess
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from youchannel_engine.pipeline.edit.captions import (
    Palavra,
    blocos_de_legenda,
    palavras_da_transcricao,
    queima_legendas,
)
from youchannel_engine.pipeline.edit.silence import SilenceError

LARGURA, ALTURA = 1080, 1920
SEGMENTOS = [
    {
        "start": 0.5,
        "end": 2.0,
        "text": "um dois",
        "words": [
            {"start": 0.5, "end": 1.0, "text": "um"},
            {"start": 1.0, "end": 2.0, "text": "dois"},
        ],
    },
]


def _video_preto(caminho: Path, largura: int = LARGURA, altura: int = ALTURA) -> Path:
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-i", f"color=c=black:s={largura}x{altura}:d=4:r=10",
            "-c:v", "mpeg4", "-pix_fmt", "yuv420p", str(caminho),
        ],
        check=True, timeout=120, capture_output=True,
    )  # fmt: skip
    return caminho


def _quadro(
    video: Path, instante: float, largura: int = LARGURA, altura: int = ALTURA
) -> np.ndarray:
    saida = subprocess.run(
        [
            "ffmpeg", "-v", "error", "-ss", f"{instante:.3f}", "-i", str(video),
            "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
        ],
        check=True, timeout=120, capture_output=True,
    )  # fmt: skip
    return np.frombuffer(saida.stdout, dtype=np.uint8).reshape(altura, largura, 3)


def _pixels_amarelos(quadro: np.ndarray) -> int:
    r, g, b = quadro[..., 0], quadro[..., 1], quadro[..., 2]
    return int(np.sum((r > 200) & (g > 200) & (b < 90)))


def _pixels_brancos(quadro: np.ndarray) -> int:
    return int(np.sum(np.all(quadro > 200, axis=-1)))


def test_rf17_legenda_no_quadro(tmp_path: Path) -> None:
    video = _video_preto(tmp_path / "bruto.mp4")
    destino = tmp_path / "legendado.mp4"
    blocos = blocos_de_legenda(palavras_da_transcricao(SEGMENTOS))

    queima_legendas(video, blocos, destino)

    com_legenda = _quadro(destino, 0.75)  # "um" está sendo falada
    assert _pixels_amarelos(com_legenda) > 500
    assert _pixels_brancos(com_legenda) > 500  # "dois" ainda não falada, em branco
    sem_legenda = _quadro(destino, 3.5)  # depois do último bloco
    assert _pixels_amarelos(sem_legenda) == 0
    assert _pixels_brancos(sem_legenda) == 0
    assert not list(tmp_path.glob("*.ass"))  # o ASS temporário foi apagado
    assert video.exists()  # o bruto não muda (RN-05)


def test_fc22_t02_legenda_longa_nao_invade_as_margens(tmp_path: Path) -> None:
    """RF-17: num 9:16 de 1080x1920, nenhum pixel de texto nas colunas das margens laterais."""
    largura, altura, margem = 1080, 1920, 60
    textos = "Hoje vamos falar sobre planejamento financeiro".split()
    palavras = [Palavra(i * 0.5, i * 0.5 + 0.5, texto) for i, texto in enumerate(textos)]
    blocos = blocos_de_legenda(palavras)
    video = _video_preto(tmp_path / "bruto.mp4", largura, altura)
    destino = tmp_path / "legendado.mp4"

    queima_legendas(video, blocos, destino)

    for bloco in blocos:
        quadro = _quadro(destino, (bloco.inicio + bloco.fim) / 2, largura, altura)
        assert _pixels_brancos(quadro) + _pixels_amarelos(quadro) > 500
        # O contorno é preto sobre fundo preto: qualquer pixel claro é texto.
        bordas = np.concatenate([quadro[:, :margem], quadro[:, -margem:]], axis=1)
        assert int(bordas.max()) < 90, [p.texto for p in bloco.palavras]


def test_fc22_t06_video_estreito_nao_invade_as_margens(tmp_path: Path) -> None:
    """RF-17: em 1080x2400 (reenquadramento desligado) o texto ampliado continua nas margens."""
    largura, altura, margem = 1080, 2400, 60
    textos = "desenvolvimento profissional organizacional".split()
    palavras = [Palavra(i * 0.5, i * 0.5 + 0.5, texto) for i, texto in enumerate(textos)]
    video = _video_preto(tmp_path / "bruto.mp4", largura, altura)
    destino = tmp_path / "legendado.mp4"

    queima_legendas(video, blocos_de_legenda(palavras), destino)

    for palavra in palavras:
        instante = (palavra.inicio + palavra.fim) / 2
        quadro = _quadro(destino, instante, largura, altura)
        assert _pixels_brancos(quadro) + _pixels_amarelos(quadro) > 500
        bordas = np.concatenate([quadro[:, :margem], quadro[:, -margem:]], axis=1)
        assert int(bordas.max()) < 90, palavra.texto


def _quadros(video: Path) -> np.ndarray:
    saida = subprocess.run(
        [
            "ffmpeg", "-v", "error", "-i", str(video),
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
        ],
        check=True, timeout=120, capture_output=True,
    )  # fmt: skip
    return np.frombuffer(saida.stdout, dtype=np.uint8).reshape(-1, ALTURA, LARGURA, 3)


def test_fc22_t07_palavra_zerada_aparece_em_algum_quadro(tmp_path: Path) -> None:
    """RF-17: a 30 fps, a palavra de duração zero tem de ocupar ao menos um quadro."""
    tempos = [
        ("desenvolvimento", 0.0, 0.6),
        ("profissional", 0.6, 1.1),
        ("internacionalização", 1.1, 1.1),
        ("responsabilidade", 1.1, 1.8),
    ]
    blocos = blocos_de_legenda([Palavra(i, f, t) for t, i, f in tempos])
    # Mesmos tempos, só sem o texto da palavra: a diferença entre os vídeos é ela.
    sem_palavra = [
        replace(
            b,
            palavras=tuple(
                replace(p, texto="") if p.texto == "internacionalização" else p for p in b.palavras
            ),
        )
        for b in blocos
    ]
    video = tmp_path / "bruto.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-i", f"color=c=black:s={LARGURA}x{ALTURA}:d=2:r=30",
            "-c:v", "mpeg4", "-pix_fmt", "yuv420p", str(video),
        ],
        check=True, timeout=120, capture_output=True,
    )  # fmt: skip

    queima_legendas(video, blocos, tmp_path / "com.mp4")
    queima_legendas(video, sem_palavra, tmp_path / "sem.mp4")

    com, sem = _quadros(tmp_path / "com.mp4"), _quadros(tmp_path / "sem.mp4")
    diferentes = [
        i
        for i, (a, b) in enumerate(zip(com, sem, strict=True))
        if _pixels_brancos(a) + _pixels_amarelos(a) > _pixels_brancos(b) + _pixels_amarelos(b) + 500
    ]
    assert diferentes


def test_fc1_t15_ass_por_item_e_apagado_mesmo_com_falha(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R1-B4: cada destino usa o próprio ASS e o arquivo some no fim, com ou sem erro."""
    vistos: list[tuple[str, bool]] = []

    def falso(comando: list[str], **kwargs: Any) -> None:
        filtro = comando[comando.index("-vf") + 1]
        nome = filtro.removeprefix("ass=")
        vistos.append((nome, (Path(kwargs["cwd"]) / nome).exists()))
        if comando[-1].startswith("item-2"):
            raise subprocess.CalledProcessError(1, comando, stderr="boom")

    monkeypatch.setattr(subprocess, "run", falso)
    blocos = blocos_de_legenda(palavras_da_transcricao(SEGMENTOS))
    video = tmp_path / "bruto.mp4"

    queima_legendas(video, blocos, tmp_path / "item-1-legendado.mp4")
    with pytest.raises(SilenceError):
        queima_legendas(video, blocos, tmp_path / "item-2-legendado.mp4")

    assert vistos[0][0] != vistos[1][0]  # nomes distintos por item
    assert all(existia for _, existia in vistos)
    assert not list(tmp_path.glob("*.ass"))

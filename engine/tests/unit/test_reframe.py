"""Funções puras do reenquadramento 9:16 (RF-19): recorte, suavização e expressão de x."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from youchannel_engine.pipeline.edit.reframe import (
    expressao_de_x,
    largura_do_recorte,
    preenche_e_suaviza,
    reenquadrar,
)


def test_rf19_recorte_9_16_sobre_altura_inteira_e_par() -> None:
    assert largura_do_recorte(1920, 1080) == 606
    assert largura_do_recorte(1920, 1080) % 2 == 0
    assert largura_do_recorte(640, 2000) == 640  # nunca maior que a fonte


def test_rf19_sem_rosto_centraliza() -> None:
    assert preenche_e_suaviza([None, None]) == [0.5, 0.5]


def test_rf19_preenche_quadros_sem_rosto_com_o_ultimo_conhecido() -> None:
    assert preenche_e_suaviza([None, 0.2, None, 0.8], janela=1) == [0.2, 0.2, 0.2, 0.8]


def test_rf19_suavizacao_por_media_movel() -> None:
    suavizados = preenche_e_suaviza([0.0, 1.0, 0.0], janela=3)
    assert suavizados == pytest.approx([0.5, 1 / 3, 0.5])


def test_rf19_expressao_interpola_linearmente_entre_amostras() -> None:
    expr = expressao_de_x([(0.0, 0.0), (2.0, 100.0)])
    assert expr == "if(lt(t,2.0000),0.00+50.0000*(t-0.0000),100.00)"


def test_rf19_expressao_com_uma_amostra_e_constante() -> None:
    assert expressao_de_x([(0.0, 42.0)]) == "42.00"
    assert expressao_de_x([]) == "0"


def test_fc1_t14_reframe_de_video_longo_nao_falha(tmp_path: Path) -> None:
    """R1-B2: vídeo de 60 s gera ~120 amostras; a expressão aninhada estourava o FFmpeg."""
    origem = tmp_path / "longo.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-i", "testsrc=size=320x180:rate=5:duration=60",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=60",
            "-c:v", "mpeg4", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(origem),
        ],
        check=True,
        timeout=300,
    )  # fmt: skip
    destino = tmp_path / "vertical.mp4"
    resultado = reenquadrar(origem, destino)
    assert resultado.amostras > 100
    assert destino.stat().st_size > 0


def test_fc1_t14_expressao_nao_cresce_em_profundidade_com_o_numero_de_chaves() -> None:
    chaves = [(i * 0.5, float(i % 7) * 10) for i in range(400)]
    expr = expressao_de_x(chaves)
    profundidade = maxima = 0
    for ch in expr:
        profundidade += (ch == "(") - (ch == ")")
        maxima = max(maxima, profundidade)
    assert maxima < 40

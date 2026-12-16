"""Funções puras do corte de silêncios (RF-18): leitura do FFmpeg, falas e remapeamento."""

from __future__ import annotations

import pytest

from youchannel_engine.pipeline.edit.silence import (
    interpreta_duracao,
    interpreta_silencios,
    intervalos_de_fala,
    mapear_tempo,
    remapear_segmentos,
)

SAIDA_SILENCEDETECT = """\
[silencedetect @ 0x1] silence_start: 2
[silencedetect @ 0x1] silence_end: 5.01 | silence_duration: 3.01
[silencedetect @ 0x1] silence_start: 6.2
"""


def test_rf18_le_pares_de_silencio_e_fecha_no_fim_do_arquivo() -> None:
    intervalos = interpreta_silencios(SAIDA_SILENCEDETECT, duracao_s=7.0)
    assert intervalos == [(2.0, 5.01), (6.2, 7.0)]


def test_rf18_le_duracao_do_cabecalho_do_ffmpeg() -> None:
    cabecalho = "  Duration: 00:01:02.50, start: 0.000000, bitrate: 500 kb/s"
    assert interpreta_duracao(cabecalho) == pytest.approx(62.5)


def test_rf18_intervalos_de_fala_sao_o_complemento_dos_silencios() -> None:
    assert intervalos_de_fala(7.0, [(2.0, 5.0)]) == [(0.0, 2.0), (5.0, 7.0)]


def test_rf18_silencio_no_inicio_e_no_fim_sao_removidos() -> None:
    assert intervalos_de_fala(7.0, [(0.0, 1.0), (6.0, 7.0)]) == [(1.0, 6.0)]


def test_rf18_tudo_silencio_nao_deixa_fala() -> None:
    assert intervalos_de_fala(7.0, [(0.0, 7.0)]) == []


def test_rf18_mapeia_tempo_descontando_os_silencios_anteriores() -> None:
    fala = [(0.0, 2.0), (5.0, 7.0)]
    assert mapear_tempo(1.0, fala) == pytest.approx(1.0)
    assert mapear_tempo(3.0, fala) == pytest.approx(2.0)
    assert mapear_tempo(6.0, fala) == pytest.approx(3.0)


def test_rf18_remapeia_segmentos_e_palavras_e_descarta_os_que_ficam_no_silencio() -> None:
    fala = [(0.0, 2.0), (5.0, 7.0)]
    segmentos = [
        {"start": 0.0, "end": 1.5, "text": "a", "words": [{"start": 0.0, "end": 1.5, "text": "a"}]},
        {"start": 2.5, "end": 4.5, "text": "silêncio", "words": []},
        {"start": 5.5, "end": 6.5, "text": "b", "words": [{"start": 5.5, "end": 6.5, "text": "b"}]},
    ]
    novos = remapear_segmentos(segmentos, fala)
    assert [(s["start"], s["end"], s["text"]) for s in novos] == [(0.0, 1.5, "a"), (2.5, 3.5, "b")]
    assert novos[1]["words"] == [{"start": 2.5, "end": 3.5, "text": "b"}]

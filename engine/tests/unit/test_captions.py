"""Blocos e arquivo ASS das legendas dinâmicas (RF-17), sem FFmpeg."""

from __future__ import annotations

from youchannel_engine.pipeline.edit.captions import (
    MAX_PALAVRAS,
    Palavra,
    blocos_de_legenda,
    gera_ass,
    palavras_da_transcricao,
)


def _palavras(n: int, intervalo: float = 0.5) -> list[Palavra]:
    return [Palavra(i * intervalo, i * intervalo + intervalo, f"p{i}") for i in range(n)]


def test_rf17_quebra_bloco_a_cada_seis_palavras() -> None:
    blocos = blocos_de_legenda(_palavras(MAX_PALAVRAS * 2 + 1))
    assert [len(b.palavras) for b in blocos] == [MAX_PALAVRAS, MAX_PALAVRAS, 1]


def test_rf17_quebra_bloco_em_pausa_longa() -> None:
    palavras = [Palavra(0.0, 0.5, "a"), Palavra(0.6, 1.0, "b"), Palavra(3.0, 3.4, "c")]
    blocos = blocos_de_legenda(palavras)
    assert [[p.texto for p in b.palavras] for b in blocos] == [["a", "b"], ["c"]]


def test_rf17_palavras_vem_dos_segmentos_com_tempo_por_palavra() -> None:
    segmentos = [
        {"start": 0.0, "end": 1.0, "text": "oi tudo", "words": [
            {"start": 0.0, "end": 0.4, "text": "oi"},
            {"start": 0.5, "end": 1.0, "text": "tudo"},
        ]},
        {"start": 2.0, "end": 2.5, "text": "fim", "words": []},
    ]  # fmt: skip
    palavras = palavras_da_transcricao(segmentos)
    assert [(p.texto, p.inicio) for p in palavras] == [("oi", 0.0), ("tudo", 0.5), ("fim", 2.0)]


def test_rf17_ass_tem_destaque_por_palavra_em_centesimos() -> None:
    bloco = blocos_de_legenda([Palavra(1.0, 1.5, "olá"), Palavra(1.5, 2.25, "mundo")])
    ass = gera_ass(bloco)
    assert "Dialogue: 0,0:00:01.00,0:00:02.25,Padrao,,0,0,0,,{\\k50}olá {\\k75}mundo" in ass
    assert "PlayResX: 1080" in ass and "PlayResY: 1920" in ass


def test_rf17_escapa_chaves_no_texto() -> None:
    ass = gera_ass(blocos_de_legenda([Palavra(0.0, 0.5, "{x}")]))
    assert "\\{x\\}" in ass

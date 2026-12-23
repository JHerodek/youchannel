"""Blocos e arquivo ASS das legendas dinâmicas (RF-17), sem FFmpeg."""

from __future__ import annotations

import re
from itertools import pairwise

import pytest

from youchannel_engine.pipeline.edit.captions import (
    MAX_PALAVRAS,
    Bloco,
    Palavra,
    _largura_estimada,
    blocos_de_legenda,
    gera_ass,
    palavras_da_transcricao,
)


def _palavras(n: int, intervalo: float = 0.5) -> list[Palavra]:
    return [Palavra(i * intervalo, i * intervalo + intervalo, f"p{i}") for i in range(n)]


def _eventos(ass: str) -> list[tuple[int, int, str]]:
    """Início e fim (centésimos) e texto de cada `Dialogue`."""

    def cs(tempo: str) -> int:
        horas, minutos, segundos = tempo.split(":")
        return int(horas) * 360000 + int(minutos) * 6000 + round(float(segundos) * 100)

    campos = [e.split(",", 9) for e in ass.splitlines() if e.startswith("Dialogue")]
    return [(cs(c[1]), cs(c[2]), c[9]) for c in campos]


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


def test_fc22_t03_destaque_acompanha_a_pausa() -> None:
    palavras = [
        Palavra(0.2, 0.4, "um"),
        Palavra(1.1, 1.3, "dois"),
        Palavra(1.8, 2.0, "três"),
        Palavra(2.8, 3.0, "quatro"),
    ]
    ass = gera_ass(blocos_de_legenda(palavras))

    # Cada destaque começa quando a palavra é falada: a pausa fica com a palavra anterior.
    assert [int(k) for k in re.findall(r"\\k(\d+)", ass)] == [90, 70, 100, 20]


def test_fc22_t03_soma_dos_k_bate_com_o_tempo_do_bloco() -> None:
    # Tempos quebrados: arredondar cada palavra isolada perderia ou ganharia centésimos.
    palavras = [Palavra(0.004 + i * 0.333, 0.104 + i * 0.333, f"p{i}") for i in range(6)]
    eventos = [e for e in gera_ass(blocos_de_legenda(palavras)).splitlines() if "Dialogue" in e]

    assert len(eventos) == 1
    duracoes = [int(k) for k in re.findall(r"\\k(\d+)", eventos[0])]
    assert eventos[0].startswith("Dialogue: 0,0:00:00.00,0:00:01.77,")
    assert sum(duracoes) == 177
    inicios = [sum(duracoes[:i]) for i in range(6)]
    assert inicios == [round(p.inicio * 100) for p in palavras]


def test_fc22_t02_legenda_cabe_na_largura() -> None:
    # Larguras em px no 1080x1920 (Arial Bold, fonte 72), medidas na Liberation Sans Bold.
    larguras = {
        "Hoje": 144, "vamos": 211, "falar": 147, "sobre": 179,
        "planejamento": 434, "financeiro": 315,
    }  # fmt: skip
    espaco = 18
    disponivel = 1080 - 60 - 60
    palavras = [Palavra(i * 0.5, i * 0.5 + 0.5, texto) for i, texto in enumerate(larguras)]

    blocos = blocos_de_legenda(palavras)

    assert [p for b in blocos for p in b.palavras] == palavras
    for bloco in blocos:
        textos = [p.texto for p in bloco.palavras]
        largura = sum(larguras[t] for t in textos) + espaco * (len(textos) - 1)
        assert largura <= disponivel, textos


def test_fc22_t02_palavra_maior_que_a_linha_reduz_a_fonte_so_no_evento_dela() -> None:
    palavra = "W" * 17  # 17 x 944/1000 em x 64,45 px = 1034 px na fonte 72
    largura_na_fonte_72 = 17 * 944 / 1000 * 72 * 2048 / (1854 + 434)
    disponivel = 1080 - 2 * (60 + 5)
    palavras = [Palavra(0.0, 0.5, "oi"), Palavra(2.0, 2.5, palavra)]

    eventos = [e for e in gera_ass(blocos_de_legenda(palavras)).splitlines() if "Dialogue" in e]

    assert "\\fs" not in eventos[0]
    reducao = re.search(r",,\{\\fs(\d+)\}\{\\k50\}" + palavra + "$", eventos[1])
    assert reducao, eventos[1]
    tamanho = int(reducao.group(1))
    assert tamanho < 72
    assert largura_na_fonte_72 * tamanho / 72 <= disponivel


def test_fc22_t02_segmento_sem_words_vira_palavras_com_tempo_proporcional() -> None:
    frase = "hoje vamos falar sobre planejamento financeiro para quem quer guardar dinheiro"
    palavras = palavras_da_transcricao([{"start": 10.0, "end": 16.0, "text": f" {frase} "}])

    assert [p.texto for p in palavras] == frase.split()
    assert palavras[0].inicio == 10.0 and palavras[-1].fim == 16.0
    assert all(10.0 <= p.inicio < p.fim <= 16.0 for p in palavras)
    assert all(a.inicio < b.inicio and a.fim <= b.inicio for a, b in pairwise(palavras))
    por_caractere = 6.0 / len(frase.replace(" ", ""))
    for p in palavras:
        assert abs((p.fim - p.inicio) - len(p.texto) * por_caractere) < 1e-9
    assert "\\fs" not in gera_ass(blocos_de_legenda(palavras))


def test_fc22_t02_legenda_normal_nao_muda_o_tamanho_da_fonte() -> None:
    ass = gera_ass(blocos_de_legenda(_palavras(MAX_PALAVRAS * 2 + 1)))
    assert "\\fs" not in ass


def test_fc22_t05_palavra_de_duracao_zero_aparece() -> None:
    tempos = [
        ("desenvolvimento", 0.0, 0.6),
        ("profissional", 0.6, 1.1),
        ("internacionalização", 1.1, 1.1),
        ("responsabilidade", 1.1, 1.8),
    ]
    words = [{"text": t, "start": i, "end": f} for t, i, f in tempos]

    ass = gera_ass(blocos_de_legenda(palavras_da_transcricao([{"words": words}])))

    eventos = [e.split(",", 9) for e in ass.splitlines() if e.startswith("Dialogue")]
    assert all(campos[2] > campos[1] for campos in eventos), eventos
    textos = " ".join(campos[9] for campos in eventos)
    for texto, _, _ in tempos:
        assert texto in textos


def test_fc22_t05_bloco_sem_palavras_nao_quebra_gera_ass() -> None:
    ass = gera_ass([Bloco(0.0, 1.0, ())])

    (evento,) = [e.split(",", 9) for e in ass.splitlines() if e.startswith("Dialogue")]
    assert evento[2] > evento[1]
    assert evento[9] == ""


def test_fc22_t06_video_mais_estreito_que_9_16_usa_largura_util_proporcional() -> None:
    """RF-17: em 1080x2400 o libass amplia a fonte em 2400/1920; a linha útil encolhe junto."""
    textos = "desenvolvimento profissional organizacional".split()
    palavras = [Palavra(i * 0.5, i * 0.5 + 0.5, texto) for i, texto in enumerate(textos)]
    blocos = blocos_de_legenda(palavras)

    ass = gera_ass(blocos, 1080, 2400)

    disponivel = (1080 - 2 * (60 + 5)) / (2400 / 1920)
    vistas: list[str] = []
    for evento in [e for e in ass.splitlines() if e.startswith("Dialogue")]:
        texto = evento.split(",,", 2)[-1]
        reducao = re.search(r"\\fs(\d+)", texto)
        termos = re.sub(r"\{[^}]*\}", "", texto).split()
        largura = _largura_estimada([Palavra(0.0, 1.0, t) for t in termos])
        assert largura * (int(reducao.group(1)) if reducao else 72) / 72 <= disponivel, termos
        assert reducao is None or len(termos) == 1, termos  # primeiro menos palavras
        vistas += termos
    assert vistas == textos
    assert "PlayResX: 1080\nPlayResY: 1920" in ass


def test_fc22_t06_9_16_e_mais_largo_nao_mudam() -> None:
    blocos = blocos_de_legenda(_palavras(MAX_PALAVRAS * 2 + 1))
    referencia = gera_ass(blocos)

    for largura, altura in [(1080, 1920), (540, 960), (1920, 1080), (1080, 1080)]:
        assert gera_ass(blocos, largura, altura) == referencia, (largura, altura)


def test_fc22_t07_palavra_zerada_tem_25_cs() -> None:
    """RF-17: 1 cs é menor que um quadro; a palavra zerada precisa de 25 cs para aparecer."""
    palavras = [
        Palavra(0.0, 0.6, "desenvolvimento"),
        Palavra(0.6, 1.1, "profissional"),
        Palavra(1.1, 1.1, "internacionalização"),
        Palavra(1.1, 1.8, "responsabilidade"),
    ]

    eventos = _eventos(gera_ass(blocos_de_legenda(palavras)))

    zerada = next(e for e in eventos if "internacionalização" in e[2])
    assert zerada[1] - zerada[0] >= 25
    for inicio, fim, texto in eventos:
        assert fim > inicio, texto
        assert sum(int(k) for k in re.findall(r"\\k(\d+)", texto)) == fim - inicio
    assert all(a[1] <= b[0] for a, b in pairwise(eventos))
    for palavra in palavras:
        assert any(palavra.texto in texto for _, _, texto in eventos)


@pytest.mark.parametrize(
    "tempos",
    [
        [(0.0, 0.0), (0.0, 0.0), (0.0, 0.0)],
        [(0.0, 0.0), (0.0, 2.0)],
        [(0.0, 2.0), (2.0, 2.0)],
        [(0.0, 0.1), (0.1, 0.1), (0.1, 0.2)],
        [(0.0, 0.01), (0.01, 0.01), (0.01, 0.02)],
        [(0.0, 1.0), (1.0, 1.0), (1.0, 1.0), (1.0, 2.0)],
        [(5.0, 5.0)],
    ],
)
def test_fc22_t07_nenhum_evento_fica_sem_duracao(tempos: list[tuple[float, float]]) -> None:
    blocos = [
        Bloco(inicio, fim, (Palavra(inicio, fim, f"p{i}"),))
        for i, (inicio, fim) in enumerate(tempos)
    ]

    eventos = _eventos(gera_ass(blocos))

    assert len(eventos) == len(blocos)
    assert all(fim > inicio >= 0 for inicio, fim, _ in eventos)
    assert all(a[1] <= b[0] for a, b in pairwise(eventos))

"""Legendas dinâmicas queimadas no vídeo com destaque da palavra falada (RF-17).

A transcrição (palavras com tempo) vira blocos de até MAX_PALAVRAS numa linha, separados
também por pausas longas e pela largura estimada do texto (o bloco tem de caber na tela). Cada
bloco vai para um arquivo ASS com `\\k` (destaque por palavra, que dura até a palavra seguinte
começar, pausa incluída); palavra que sozinha é mais larga que a linha ganha um `\\fs` menor só no
evento dela (o texto nunca é cortado). Em vídeo mais estreito que 9:16 o libass amplia a fonte
pela altura, e a linha útil encolhe na mesma proporção. Segmento sem tempo por palavra é dividido
em palavras, com o tempo dele repartido pelo número de caracteres.
O FFmpeg queima com o filtro `ass` (libass). O arquivo ASS fica ao lado do destino e o FFmpeg
roda com esse diretório como cwd, para não escapar caminhos do Windows no filtro. O nome do ASS
deriva do destino (um por item, sem colisão entre workers) e o arquivo é apagado no fim.
Sem chamada de rede; lista de argumentos e timeout (code-style.md).
"""

from __future__ import annotations

import json
import re
import subprocess
import unicodedata
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path
from typing import Any

from youchannel_engine.pipeline.edit.reframe import _ffprobe_ao_lado, le_dimensoes
from youchannel_engine.pipeline.edit.silence import (
    FILTRO_DIMENSOES_PARES,
    SilenceError,
    limite_de_tempo,
    limite_do_corte,
    saida_atomica,
)

MAX_PALAVRAS = 6
PAUSA_QUEBRA_S = 0.8
DURACAO_MINIMA_CS = 25  # evento mais curto que um quadro não aparece no vídeo
FONTE = "Arial"
TAMANHO_FONTE = 72
LARGURA_TELA, ALTURA_TELA = 1080, 1920  # PlayRes do ASS
MARGEM_LATERAL = 60
CONTORNO = 5
LARGURA_LINHA = LARGURA_TELA - 2 * (MARGEM_LATERAL + CONTORNO)
# Larguras da Arial Bold em milésimos de em. Caractere fora da tabela conta como 1 em (folga).
_LARGURAS_ARIAL_BOLD = {
    caractere: largura
    for largura, caracteres in (
        (238, "'"), (278, " ijlI,./\\‘’"), (280, "|"), (333, "ft!()-:;[]`"), (365, "º"),
        (370, "ª"), (389, "r*{}"), (400, "°"), (474, '"'), (500, "z“”"),
        (556, "aceksvxyJ0123456789#$_–€«»"), (584, "+<=>^~"), (611, "bdghnopquFLTZ?ß"),
        (667, "EPSVXY"), (722, "ABCDHKNRU&"), (778, "wGOQ"), (833, "M"), (889, "m%"),
        (944, "W"), (975, "@"),
    )
    for caractere in caracteres
}  # fmt: skip
# No libass o tamanho da fonte é a altura da célula (ascendente + descendente), não o em.
_PIXELS_POR_EM = TAMANHO_FONTE * 2048 / (1854 + 434)
# Formato ASS usa &HAABBGGRR. Branco e amarelo (destaque) com contorno preto.
COR_FALADA = "&H0000FFFF"  # amarelo: palavra já falada (PrimaryColour)
COR_A_FALAR = "&H00FFFFFF"  # branco: ainda não falada (SecondaryColour)
COR_CONTORNO = "&H00000000"
SONDA_AUDIO_TIMEOUT_S = 60.0
# Codecs de áudio que o MP4 aceita por cópia; os demais (WMA, ADPCM, PCM de 8 bits…) viram AAC.
AUDIO_COPIAVEL_EM_MP4 = frozenset(
    {"aac", "mp3", "mp2", "ac3", "eac3", "alac", "flac", "opus", "vorbis"}
    | {"pcm_s16le", "pcm_s16be", "pcm_s24le", "pcm_s32le", "pcm_f32le"}
)


@dataclass(frozen=True, slots=True)
class Palavra:
    inicio: float
    fim: float
    texto: str


@dataclass(frozen=True, slots=True)
class Bloco:
    inicio: float
    fim: float
    palavras: tuple[Palavra, ...]


def _divide_segmento(inicio: float, fim: float, texto: str) -> list[Palavra]:
    """Palavras do texto, com o tempo do segmento repartido pelo número de caracteres."""
    termos = texto.split()
    total = sum(len(termo) for termo in termos)
    palavras: list[Palavra] = []
    antes = 0
    for termo in termos:
        depois = antes + len(termo)
        palavras.append(
            Palavra(
                inicio + (fim - inicio) * antes / total,
                inicio + (fim - inicio) * depois / total,
                termo,
            )
        )
        antes = depois
    return palavras


def palavras_da_transcricao(segmentos: list[dict[str, Any]]) -> list[Palavra]:
    """Palavras com tempo, em ordem. Segmento sem `words` é dividido em palavras."""
    palavras: list[Palavra] = []
    for segmento in segmentos:
        if segmento.get("words"):
            for palavra in segmento["words"]:
                texto = str(palavra["text"]).strip()
                if texto:
                    palavras.append(Palavra(float(palavra["start"]), float(palavra["end"]), texto))
        else:
            texto = str(segmento.get("text", "")).strip()
            if texto:
                inicio, fim = float(segmento["start"]), float(segmento["end"])
                palavras.extend(_divide_segmento(inicio, fim, texto))
    return sorted(palavras, key=lambda p: p.inicio)


def _largura_estimada(palavras: list[Palavra]) -> float:
    """Largura em pixels da linha com as palavras, na tela de LARGURA_TELA."""
    texto = unicodedata.normalize("NFD", " ".join(p.texto for p in palavras))
    return (
        _PIXELS_POR_EM
        / 1000
        * sum(_LARGURAS_ARIAL_BOLD.get(c, 1000) for c in texto if not unicodedata.combining(c))
    )


def _largura_util(largura_video: int, altura_video: int) -> float:
    """Largura da linha, nas unidades do PlayRes, para um vídeo com essas dimensões.

    O libass amplia a fonte por altura_video / ALTURA_TELA; em vídeo mais estreito que 9:16 cabe
    proporcionalmente menos texto. Em 9:16 ou mais largo vale LARGURA_LINHA.
    """
    proporcao = (largura_video / altura_video) / (LARGURA_TELA / ALTURA_TELA)
    return LARGURA_LINHA * min(1.0, proporcao)


def blocos_de_legenda(palavras: list[Palavra], largura_util: float = LARGURA_LINHA) -> list[Bloco]:
    """Agrupa palavras em blocos de até MAX_PALAVRAS que caibam numa linha.

    Quebra também em pausas longas.
    """
    blocos: list[Bloco] = []
    atual: list[Palavra] = []
    for palavra in palavras:
        if atual:
            pausa = palavra.inicio - atual[-1].fim
            if (
                len(atual) >= MAX_PALAVRAS
                or pausa > PAUSA_QUEBRA_S
                or _largura_estimada([*atual, palavra]) > largura_util
            ):
                blocos.append(Bloco(atual[0].inicio, atual[-1].fim, tuple(atual)))
                atual = []
        atual.append(palavra)
    if atual:
        blocos.append(Bloco(atual[0].inicio, atual[-1].fim, tuple(atual)))
    return blocos


def _centesimos(segundos: float) -> int:
    """Instante em centésimos de segundo, a precisão que o ASS usa."""
    return round(max(0.0, segundos) * 100)


def _tempo_ass(segundos: float) -> str:
    """H:MM:SS.cc."""
    centesimos = _centesimos(segundos)
    horas, resto = divmod(centesimos, 360000)
    minutos, resto = divmod(resto, 6000)
    return f"{horas}:{minutos:02d}:{resto // 100:02d}.{resto % 100:02d}"


def _texto_ass(texto: str) -> str:
    """Texto dentro de um evento ASS: chaves e barras invertidas escapadas."""
    return texto.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}").replace("\n", " ")


def _ajuste_de_fonte(bloco: Bloco, largura_util: float) -> str:
    """Override `\\fs` para o bloco que não cabe na linha (palavra longa demais); senão, vazio."""
    largura = _largura_estimada(list(bloco.palavras))
    if largura <= largura_util:
        return ""
    return f"{{\\fs{int(TAMANHO_FONTE * largura_util / largura)}}}"


def _estende_zerado(i: int, inicios: list[int], fins: list[int]) -> None:
    """Dá até DURACAO_MINIMA_CS ao bloco `i`, de duração zero, alterando as listas no lugar.

    Primeiro usa o silêncio ao redor; depois o que os vizinhos (anterior, depois seguinte) têm
    além do mínimo; se ainda faltar, divide o tempo com eles. Nenhum vizinho é zerado.
    """
    ultimo = i == len(inicios) - 1

    def falta() -> int:
        return max(0, DURACAO_MINIMA_CS - (fins[i] - inicios[i]))

    # Depois do último bloco o vídeo pode já ter acabado: ali se recua antes de avançar.
    if not ultimo:
        fins[i] += min(falta(), max(0, inicios[i + 1] - fins[i]))
    inicios[i] -= min(falta(), max(0, inicios[i] - (fins[i - 1] if i else 0)))
    for divide in (False, True):
        if i:
            sobra = inicios[i] - inicios[i - 1]
            sobra = (sobra - (fins[i] - inicios[i])) // 2 if divide else sobra - DURACAO_MINIMA_CS
            cedido = max(0, min(falta(), sobra))
            if cedido:
                inicios[i] -= cedido
                fins[i - 1] = min(fins[i - 1], inicios[i])
        if not ultimo:
            sobra = fins[i + 1] - fins[i]
            sobra = (sobra - (fins[i] - inicios[i])) // 2 if divide else sobra - DURACAO_MINIMA_CS
            cedido = max(0, min(falta(), sobra))
            if cedido:
                fins[i] += cedido
                inicios[i + 1] = max(inicios[i + 1], fins[i])
    if ultimo:
        fins[i] += falta()
    fins[i] = max(fins[i], inicios[i] + 1)


def _intervalos_cs(blocos: list[Bloco]) -> list[tuple[int, int]]:
    """Início e fim de cada evento em centésimos, sempre com fim > início.

    Bloco de duração zero não ocuparia nenhum quadro: ganha DURACAO_MINIMA_CS, ou o que couber
    sem zerar os vizinhos. Os demais só mudam quando cedem tempo a ele.
    """
    inicios = [_centesimos(b.inicio) for b in blocos]
    fins = [_centesimos(b.fim) for b in blocos]
    estendidos: set[int] = set()
    for i in range(len(blocos)):
        if i - 1 in estendidos and inicios[i] < fins[i - 1]:
            inicios[i] = fins[i - 1]
            fins[i] = max(fins[i], inicios[i])
        if fins[i] <= inicios[i]:
            _estende_zerado(i, inicios, fins)
            estendidos.add(i)
    return list(zip(inicios, fins, strict=True))


def gera_ass(
    blocos: list[Bloco], largura_video: int = LARGURA_TELA, altura_video: int = ALTURA_TELA
) -> str:
    """Conteúdo do arquivo ASS: um evento por bloco, com `\\k` por palavra (duração em cs).

    Cada `\\k` vai do início da palavra ao da próxima (na última, ao fim do bloco).
    Bloco de duração zero ganha até DURACAO_MINIMA_CS (palavra isolada continua visível).
    O PlayRes é sempre o mesmo; as dimensões do vídeo só definem quanto texto cabe na linha.
    """
    largura_util = _largura_util(largura_video, altura_video)
    # Bloco largo demais para este vídeo vira blocos com menos palavras.
    blocos = [
        parte
        for bloco in blocos
        for parte in (
            blocos_de_legenda(list(bloco.palavras), largura_util)
            if _largura_estimada(list(bloco.palavras)) > largura_util
            else [bloco]
        )
    ]
    cabecalho = [
        "[Script Info]",
        "ScriptType: v4.00+",
        f"PlayResX: {LARGURA_TELA}",
        f"PlayResY: {ALTURA_TELA}",
        "WrapStyle: 2",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
        "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Padrao,{FONTE},{TAMANHO_FONTE},{COR_FALADA},{COR_A_FALAR},{COR_CONTORNO},"
        "&H00000000,-1,0,0,0,100,100,0,0,1,"
        f"{CONTORNO},0,2,{MARGEM_LATERAL},{MARGEM_LATERAL},200,1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    eventos: list[str] = []
    for bloco, (inicio_bloco, fim_bloco) in zip(blocos, _intervalos_cs(blocos), strict=True):
        partes: list[str] = []
        if bloco.palavras:  # bloco sem palavras gera um evento de texto vazio
            # Diferença entre instantes já arredondados: a soma não acumula erro de arredondamento.
            limites = [
                inicio_bloco,
                *(
                    min(max(_centesimos(p.inicio), inicio_bloco), fim_bloco)
                    for p in bloco.palavras[1:]
                ),
                fim_bloco,
            ]
            for palavra, (inicio_cs, fim_cs) in zip(bloco.palavras, pairwise(limites), strict=True):
                duracao_cs = max(0, fim_cs - inicio_cs)
                partes.append(f"{{\\k{duracao_cs}}}{_texto_ass(palavra.texto)}")
        eventos.append(
            f"Dialogue: 0,{_tempo_ass(inicio_bloco / 100)},{_tempo_ass(fim_bloco / 100)},"
            "Padrao,,0,0,0,," + _ajuste_de_fonte(bloco, largura_util) + " ".join(partes)
        )
    return "\n".join(cabecalho + eventos) + "\n"


def _codecs_de_audio(video: Path, ffmpeg: str) -> list[str]:
    """Codec de cada faixa de áudio. Lista vazia se o ffprobe não conseguir ler o arquivo."""
    if not video.is_file():
        return []  # o FFmpeg relata o erro
    with limite_de_tempo("ler o áudio do vídeo"):
        try:
            resultado = subprocess.run(
                [
                    _ffprobe_ao_lado(ffmpeg), "-v", "error", "-select_streams", "a",
                    "-show_entries", "stream=codec_name", "-print_format", "json",
                    str(video.resolve()),
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=SONDA_AUDIO_TIMEOUT_S,
                check=True,
                stdin=subprocess.DEVNULL,
            )  # fmt: skip
        except (OSError, subprocess.CalledProcessError):
            return []  # sem a leitura, o áudio é copiado e o FFmpeg relata o erro
    faixas = json.loads(resultado.stdout).get("streams", [])
    return [str(faixa.get("codec_name", "")) for faixa in faixas]


def _argumentos_de_audio(video: Path, ffmpeg: str) -> list[str]:
    """Copia o áudio; só a faixa que o MP4 não aceita é convertida para AAC."""
    argumentos = ["-c:a", "copy"]
    for indice, codec in enumerate(_codecs_de_audio(video, ffmpeg)):
        if codec not in AUDIO_COPIAVEL_EM_MP4:
            argumentos += [f"-c:a:{indice}", "aac"]
    return argumentos


def queima_legendas(
    video: Path,
    blocos: list[Bloco],
    destino: Path,
    ffmpeg: str = "ffmpeg",
    duracao_s: float | None = None,
) -> None:
    """Grava `destino` com as legendas queimadas.

    O áudio é copiado sem reencode, salvo o que o MP4 não aceita, que vira AAC.

    O limite de tempo cresce com `duracao_s`; sem ela, vale o fim da última fala.
    """
    if duracao_s is None:
        duracao_s = blocos[-1].fim if blocos else 0.0
    pasta = destino.parent
    pasta.mkdir(parents=True, exist_ok=True)
    # Nome por destino (um por item) e só com caracteres seguros para o filtro `ass`.
    ass = pasta / f"{re.sub(r'[^A-Za-z0-9_-]', '_', destino.stem)}.ass"
    # Sem arquivo não há o que medir: o FFmpeg relata o erro.
    dimensoes = le_dimensoes(video, ffmpeg) if video.is_file() else (LARGURA_TELA, ALTURA_TELA)
    ass.write_text(gera_ass(blocos, *dimensoes), encoding="utf-8")
    try:
        audio = _argumentos_de_audio(video, ffmpeg)
        with limite_de_tempo("queimar as legendas"), saida_atomica(destino) as parcial:

            def queima(filtro: str) -> None:
                comando = [
                    ffmpeg, "-y", "-v", "error", "-i", str(video.resolve()),
                    "-vf", filtro,
                    "-map", "0:v:0", "-map", "0:a?", "-c:v", "libx264", "-preset", "veryfast",
                    "-crf", "23", "-pix_fmt", "yuv420p", *audio,
                    "-movflags", "+faststart", parcial.name,
                ]  # fmt: skip
                subprocess.run(
                    comando,
                    cwd=pasta,
                    check=True,
                    timeout=limite_do_corte(duracao_s),
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    stdin=subprocess.DEVNULL,
                )

            try:
                queima(f"ass={ass.name}")
            except subprocess.CalledProcessError as erro:
                if "not divisible by 2" not in erro.stderr:
                    raise
                # Dimensão ímpar: o codificador recusa ao abrir; corta antes de desenhar o texto.
                queima(f"{FILTRO_DIMENSOES_PARES},ass={ass.name}")
    except subprocess.CalledProcessError as erro:
        raise SilenceError(f"ffmpeg falhou ao queimar legendas: {erro.stderr[-300:]}") from erro
    finally:
        ass.unlink(missing_ok=True)

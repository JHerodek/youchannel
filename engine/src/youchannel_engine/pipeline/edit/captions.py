"""Legendas dinâmicas queimadas no vídeo com destaque da palavra falada (RF-17).

A transcrição (palavras com tempo) vira blocos de até MAX_PALAVRAS numa linha, separados
também por pausas longas. Cada bloco vai para um arquivo ASS com `\\k` (destaque por palavra),
e o FFmpeg queima com o filtro `ass` (libass). O arquivo ASS fica ao lado do destino e o FFmpeg
roda com esse diretório como cwd, para não escapar caminhos do Windows no filtro. O nome do ASS
deriva do destino (um por item, sem colisão entre workers) e o arquivo é apagado no fim.
Sem chamada de rede; lista de argumentos e timeout (code-style.md).
"""

from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from youchannel_engine.pipeline.edit.reframe import _ffprobe_ao_lado
from youchannel_engine.pipeline.edit.silence import (
    FILTRO_DIMENSOES_PARES,
    SilenceError,
    limite_de_tempo,
    limite_do_corte,
    saida_atomica,
)

MAX_PALAVRAS = 6
PAUSA_QUEBRA_S = 0.8
FONTE = "Arial"
TAMANHO_FONTE = 72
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


def palavras_da_transcricao(segmentos: list[dict[str, Any]]) -> list[Palavra]:
    """Palavras com tempo, em ordem. Segmento sem `words` vira uma palavra com o tempo dele."""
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
                palavras.append(Palavra(float(segmento["start"]), float(segmento["end"]), texto))
    return sorted(palavras, key=lambda p: p.inicio)


def blocos_de_legenda(palavras: list[Palavra]) -> list[Bloco]:
    """Agrupa palavras em blocos de até MAX_PALAVRAS, quebrando também em pausas longas."""
    blocos: list[Bloco] = []
    atual: list[Palavra] = []
    for palavra in palavras:
        if atual:
            pausa = palavra.inicio - atual[-1].fim
            if len(atual) >= MAX_PALAVRAS or pausa > PAUSA_QUEBRA_S:
                blocos.append(Bloco(atual[0].inicio, atual[-1].fim, tuple(atual)))
                atual = []
        atual.append(palavra)
    if atual:
        blocos.append(Bloco(atual[0].inicio, atual[-1].fim, tuple(atual)))
    return blocos


def _tempo_ass(segundos: float) -> str:
    """H:MM:SS.cc, a precisão que o ASS usa."""
    centesimos = round(max(0.0, segundos) * 100)
    horas, resto = divmod(centesimos, 360000)
    minutos, resto = divmod(resto, 6000)
    return f"{horas}:{minutos:02d}:{resto // 100:02d}.{resto % 100:02d}"


def _texto_ass(texto: str) -> str:
    """Texto dentro de um evento ASS: chaves e barras invertidas escapadas."""
    return texto.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}").replace("\n", " ")


def gera_ass(blocos: list[Bloco], largura: int = 1080, altura: int = 1920) -> str:
    """Conteúdo do arquivo ASS: um evento por bloco, com `\\k` por palavra (duração em cs)."""
    cabecalho = [
        "[Script Info]",
        "ScriptType: v4.00+",
        f"PlayResX: {largura}",
        f"PlayResY: {altura}",
        "WrapStyle: 2",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
        "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Padrao,{FONTE},{TAMANHO_FONTE},{COR_FALADA},{COR_A_FALAR},{COR_CONTORNO},"
        "&H00000000,-1,0,0,0,100,100,0,0,1,5,0,2,60,60,200,1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    eventos: list[str] = []
    for bloco in blocos:
        partes: list[str] = []
        for palavra in bloco.palavras:
            duracao_cs = max(1, round((palavra.fim - palavra.inicio) * 100))
            partes.append(f"{{\\k{duracao_cs}}}{_texto_ass(palavra.texto)}")
        eventos.append(
            f"Dialogue: 0,{_tempo_ass(bloco.inicio)},{_tempo_ass(bloco.fim)},Padrao,,0,0,0,,"
            + " ".join(partes)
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
    ass.write_text(gera_ass(blocos), encoding="utf-8")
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

"""Corte de silêncios (RF-18): detecção com `silencedetect`, intervalos de fala e remapeamento.

Tudo roda em FFmpeg com lista de argumentos (sem `shell=True`) e timeout (code-style.md).
O vídeo nunca sai da máquina; este módulo não faz chamada de rede.
"""

from __future__ import annotations

import contextlib
import logging
import os
import re
import subprocess
import tempfile
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DETECT_TIMEOUT_S = 300.0  # só a leitura do cabeçalho
# Detecção, corte, reenquadramento, amostragem e legendas: piso fixo mais uma margem por minuto de
# mídia, para vídeo longo não estourar o limite.
CUT_TIMEOUT_BASE_S = 1800.0
CUT_TIMEOUT_S_POR_MINUTO = 300.0
MENSAGEM_TEMPO_ESGOTADO = "o processamento do vídeo passou do tempo limite ao {acao}"

logger = logging.getLogger(__name__)

# libx264 em yuv420p recusa largura ou altura ímpar; corta no máximo 1 px por eixo.
FILTRO_DIMENSOES_PARES = "crop=trunc(iw/2)*2:trunc(ih/2)*2"

Intervalo = tuple[float, float]

_SILENCE_START = re.compile(r"silence_start: (-?\d+(?:\.\d+)?)")
_SILENCE_END = re.compile(r"silence_end: (-?\d+(?:\.\d+)?)")
_DURATION = re.compile(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)")
_STREAM_VIDEO = re.compile(r"Stream #\d+:\d+.*?: Video:")
_STREAM_AUDIO = re.compile(r"Stream #\d+:\d+.*?: Audio:")


class SilenceError(Exception):
    """FFmpeg falhou ao detectar ou cortar; o job decide entre retentativa e falha."""


@contextlib.contextmanager
def limite_de_tempo(acao: str) -> Iterator[None]:
    """Tempo esgotado do FFmpeg vira `SilenceError`, que os handlers retentam (RN-06)."""
    try:
        yield
    except subprocess.TimeoutExpired as erro:
        raise SilenceError(MENSAGEM_TEMPO_ESGOTADO.format(acao=acao)) from erro


def limite_do_corte(duracao_s: float) -> float:
    return CUT_TIMEOUT_BASE_S + CUT_TIMEOUT_S_POR_MINUTO * duracao_s / 60


@contextlib.contextmanager
def saida_atomica(destino: Path) -> Iterator[Path]:
    """Caminho temporário ao lado de `destino`, que só o substitui se o bloco terminar sem erro.

    O FFmpeg grava nele: uma falha não deixa `destino` truncado (R7-2). A extensão é mantida
    porque o FFmpeg escolhe o formato por ela.
    """
    parcial = destino.with_name(f"{destino.stem}.{uuid.uuid4().hex[:8]}.parcial{destino.suffix}")
    try:
        yield parcial
        if parcial.exists():  # sem saída não há o que trocar
            os.replace(parcial, destino)
    finally:
        parcial.unlink(missing_ok=True)


def apagar_parciais_orfaos(pasta: Path) -> None:
    """Apaga os temporários que um motor morto no meio do render deixou (R8-5).

    São as saídas parciais de `saida_atomica` e os grafos `.ffgraph` do corte de silêncios.

    Só pode rodar sem workers ativos: um temporário em uso seria apagado.
    """
    for parcial in (*pasta.glob("*.parcial.*"), *pasta.glob("*.ffgraph")):
        try:
            parcial.unlink(missing_ok=True)
        except OSError as erro:
            logger.warning("could not remove orphan partial file %s: %s", parcial.name, erro)
        else:
            logger.info("removed orphan partial file %s", parcial.name)


@dataclass(frozen=True, slots=True)
class Deteccao:
    duracao_s: float
    silencios: list[Intervalo]
    tem_video: bool
    tem_audio: bool


def interpreta_silencios(saida: str, duracao_s: float) -> list[Intervalo]:
    """Pares (início, fim) do `silencedetect`; silêncio até o fim termina em `duracao_s`."""
    intervalos: list[Intervalo] = []
    inicio: float | None = None
    for linha in saida.splitlines():
        achou_inicio = _SILENCE_START.search(linha)
        if achou_inicio:
            inicio = max(0.0, float(achou_inicio.group(1)))
            continue
        achou_fim = _SILENCE_END.search(linha)
        if achou_fim and inicio is not None:
            intervalos.append((inicio, min(float(achou_fim.group(1)), duracao_s)))
            inicio = None
    if inicio is not None and inicio < duracao_s:
        intervalos.append((inicio, duracao_s))
    return intervalos


def interpreta_duracao(saida: str) -> float:
    """Duração em segundos a partir da linha `Duration: HH:MM:SS.ss` do FFmpeg."""
    achou = _DURATION.search(saida)
    if achou is None:
        raise SilenceError("ffmpeg não informou a duração do vídeo")
    horas, minutos, segundos = achou.groups()
    return int(horas) * 3600 + int(minutos) * 60 + float(segundos)


def tem_faixa_de_audio(video: Path, ffmpeg: str = "ffmpeg") -> bool:
    """Há faixa de áudio? Lê só as faixas do cabeçalho: não exige a duração (R13-05)."""
    with limite_de_tempo("ler o vídeo"):
        info = subprocess.run(
            [ffmpeg, "-hide_banner", "-i", str(video)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=DETECT_TIMEOUT_S,
            check=False,
        )
    if _STREAM_AUDIO.search(info.stderr) is not None:
        return True
    if _STREAM_VIDEO.search(info.stderr) is None:
        raise SilenceError("ffmpeg não encontrou faixa de vídeo")
    return False


def detectar_silencios(
    video: Path, limiar_db: float, duracao_min_s: float, ffmpeg: str = "ffmpeg"
) -> Deteccao:
    """Roda `silencedetect` no áudio. Sem faixa de áudio, não há silêncio a cortar."""
    with limite_de_tempo("detectar silêncios"):
        info = subprocess.run(
            [ffmpeg, "-hide_banner", "-i", str(video)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=DETECT_TIMEOUT_S,
            check=False,
        )
    cabecalho = info.stderr
    duracao = interpreta_duracao(cabecalho)
    tem_video = _STREAM_VIDEO.search(cabecalho) is not None
    tem_audio = _STREAM_AUDIO.search(cabecalho) is not None
    if not tem_audio:
        return Deteccao(duracao, [], tem_video, tem_audio)
    filtro = f"silencedetect=noise={limiar_db:g}dB:d={duracao_min_s:g}"
    with limite_de_tempo("detectar silêncios"):
        resultado = subprocess.run(
            [
                ffmpeg,
                "-hide_banner",
                "-nostats",
                "-i",
                str(video),
                "-vn",
                "-af",
                filtro,
                "-f",
                "null",
                "-",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=limite_do_corte(duracao),
            check=False,
        )
    if resultado.returncode != 0:
        raise SilenceError(f"ffmpeg falhou ao detectar silêncios: {resultado.stderr[-300:]}")
    silencios = interpreta_silencios(resultado.stderr, duracao)
    return Deteccao(duracao, silencios, tem_video, tem_audio)


def intervalos_de_fala(duracao_s: float, silencios: list[Intervalo]) -> list[Intervalo]:
    """O que sobra do vídeo depois de tirar os silêncios, em ordem."""
    fala: list[Intervalo] = []
    cursor = 0.0
    for inicio, fim in sorted(silencios):
        inicio = max(inicio, cursor)
        if inicio > cursor:
            fala.append((cursor, inicio))
        cursor = max(cursor, fim)
    if cursor < duracao_s:
        fala.append((cursor, duracao_s))
    return [(a, b) for a, b in fala if b - a > 1e-3]


def mapear_tempo(tempo: float, fala: list[Intervalo]) -> float:
    """Tempo do vídeo cortado correspondente ao tempo `tempo` do original."""
    return sum(max(0.0, min(tempo, fim) - inicio) for inicio, fim in fala)


def remapear_segmentos(
    segmentos: list[dict[str, Any]], fala: list[Intervalo]
) -> list[dict[str, Any]]:
    """Reajusta início e fim de segmentos e palavras; segmento inteiro em silêncio some."""
    novos: list[dict[str, Any]] = []
    for segmento in segmentos:
        inicio = mapear_tempo(float(segmento["start"]), fala)
        fim = mapear_tempo(float(segmento["end"]), fala)
        if fim - inicio <= 0:
            continue
        palavras = [
            {
                **palavra,
                "start": mapear_tempo(float(palavra["start"]), fala),
                "end": mapear_tempo(float(palavra["end"]), fala),
            }
            for palavra in segmento.get("words", [])
        ]
        novos.append({**segmento, "start": inicio, "end": fim, "words": palavras})
    return novos


def cortar_silencios(
    video: Path,
    fala: list[Intervalo],
    destino: Path,
    tem_video: bool,
    ffmpeg: str = "ffmpeg",
    duracao_s: float | None = None,
) -> None:
    """Gera `destino` só com os trechos de fala, reencodando (corte exato, sem quadros perdidos)."""
    partes: list[str] = []
    rotulos = ""
    for indice, (inicio, fim) in enumerate(fala):
        trecho = f"start={inicio:.6f}:end={fim:.6f}"
        partes.append(f"[0:a:0]atrim={trecho},asetpts=PTS-STARTPTS[a{indice}]")
        if tem_video:
            partes.append(f"[0:v:0]trim={trecho},setpts=PTS-STARTPTS[v{indice}]")
            rotulos += f"[v{indice}][a{indice}]"
        else:
            rotulos += f"[a{indice}]"
    if tem_video:
        partes.append(f"{rotulos}concat=n={len(fala)}:v=1:a=1[outv][outa]")
        partes.append(f"[outv]{FILTRO_DIMENSOES_PARES}[parv]")
        mapas = [
            "-map",
            "[parv]",
            "-map",
            "[outa]",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "23",
        ]
    else:
        partes.append(f"{rotulos}concat=n={len(fala)}:v=0:a=1[outa]")
        mapas = ["-map", "[outa]"]
    # O grafo vai em arquivo: com muitos trechos ele passa do limite de linha de comando do Windows.
    with tempfile.NamedTemporaryFile(
        "w", suffix=".ffgraph", encoding="utf-8", dir=destino.parent, delete=False
    ) as arquivo:
        arquivo.write(";".join(partes))
        script = Path(arquivo.name)
    try:
        with limite_de_tempo("cortar os silêncios"), saida_atomica(destino) as parcial:
            comando = [
                ffmpeg, "-y", "-v", "error", "-i", str(video),
                "-filter_complex_script", str(script), *mapas,
                "-c:a", "aac", "-movflags", "+faststart", str(parcial),
            ]  # fmt: skip
            subprocess.run(
                comando,
                check=True,
                timeout=limite_do_corte(fala[-1][1] if duracao_s is None else duracao_s),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
    except subprocess.CalledProcessError as erro:
        raise SilenceError(f"ffmpeg falhou ao cortar: {erro.stderr[-300:]}") from erro
    finally:
        with contextlib.suppress(OSError):
            script.unlink()

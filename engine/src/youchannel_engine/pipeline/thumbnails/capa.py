"""Quadros sugeridos e capa com o título sobreposto (RF-20), sem rede.

Os quadros ficam em posições equidistantes do vídeo (20%, 50% e 80%). A capa é o quadro do
meio com o título em ASS (libass, o mesmo caminho das legendas). Chamadas ao FFmpeg usam lista
de argumentos e timeout, e o ASS roda com o diretório como cwd (sem escapar caminhos).
"""

from __future__ import annotations

import json
import subprocess
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from youchannel_engine.pipeline.edit.reframe import _ffprobe_ao_lado, le_dimensoes
from youchannel_engine.pipeline.edit.silence import (
    SilenceError,
    interpreta_duracao,
    limite_de_tempo,
    saida_atomica,
)

FRACOES_DOS_QUADROS: tuple[float, ...] = (0.2, 0.5, 0.8)
QUADRO_TIMEOUT_S = 300.0
ARQUIVO_ASS_CAPA = "capa.ass"
FONTE = "Arial"
TAMANHO_TITULO = 96


def instantes_dos_quadros(duracao_s: float) -> list[float]:
    """Tempos dos quadros sugeridos: equidistantes e dentro do vídeo."""
    return [round(duracao_s * fracao, 3) for fracao in FRACOES_DOS_QUADROS]


def duracao_da_faixa(faixa: Mapping[str, Any]) -> float | None:
    """Duração (s) de uma faixa do ffprobe: campo `duration` ou tag `DURATION` (MKV/WebM)."""
    duracao = faixa.get("duration")
    if duracao is not None:
        return float(duracao)
    marca = faixa.get("tags", {}).get("DURATION")
    return interpreta_duracao(f"Duration: {marca}") if marca else None


def le_duracao_do_video(video: Path, padrao_s: float, ffmpeg: str = "ffmpeg") -> float:
    """Duração da faixa de vídeo, que pode ser menor que a do arquivo (áudio mais longo).

    Sem essa informação no arquivo, vale `padrao_s`.
    """
    with limite_de_tempo("ler a duração do vídeo"):
        resultado = subprocess.run(
            [
                _ffprobe_ao_lado(ffmpeg), "-v", "error", "-select_streams", "v:0",
                "-show_entries", "stream=duration:stream_tags=DURATION",
                "-print_format", "json", str(video),
            ],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=QUADRO_TIMEOUT_S, check=False,
        )  # fmt: skip
    if resultado.returncode != 0:
        raise SilenceError(f"ffprobe falhou ao ler a duração: {resultado.stderr[-300:]}")
    for faixa in json.loads(resultado.stdout).get("streams", []):
        duracao = duracao_da_faixa(faixa)
        if duracao is not None:
            return duracao
    return padrao_s


def _texto_ass(texto: str) -> str:
    return texto.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}").replace("\n", " ")


def _ass_capa(titulo: str, largura: int, altura: int) -> str:
    """Um evento que cobre a capa inteira, centralizado (\\an5), com contorno."""
    return "\n".join(
        [
            "[Script Info]",
            "ScriptType: v4.00+",
            f"PlayResX: {largura}",
            f"PlayResY: {altura}",
            "",
            "[V4+ Styles]",
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
            "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
            "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
            f"Style: Titulo,{FONTE},{TAMANHO_TITULO},&H00FFFFFF,&H00FFFFFF,&H00000000,"
            "&H00000000,-1,0,0,0,100,100,0,0,1,8,0,5,80,80,80,1",
            "",
            "[Events]",
            "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
            "Dialogue: 0,0:00:00.00,0:00:10.00,Titulo,,0,0,0,," + _texto_ass(titulo),
            "",
        ]
    )


def _grava_imagem(comando: list[str], destino: Path, acao: str) -> bool:
    """Roda o FFmpeg num temporário e diz se saiu imagem.

    O FFmpeg termina com código 0 mesmo sem gravar nada (instante além do fim do vídeo). Só uma
    saída não vazia substitui `destino`, então sobra de execução anterior não conta.
    """
    with limite_de_tempo(acao), saida_atomica(destino) as parcial:
        subprocess.run(
            [*comando, parcial.name], cwd=destino.parent, check=True, timeout=QUADRO_TIMEOUT_S,
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )  # fmt: skip
        gravou = parcial.is_file() and parcial.stat().st_size > 0
        if not gravou:
            parcial.unlink(missing_ok=True)
    return gravou


def extrai_quadro(video: Path, instante: float, destino: Path, ffmpeg: str = "ffmpeg") -> bool:
    """Grava em `destino` o quadro do instante; False se o FFmpeg não produziu imagem."""
    comando = [
        ffmpeg, "-y", "-v", "error", "-ss", f"{instante:.3f}", "-i", str(video.resolve()),
        "-frames:v", "1", "-q:v", "2",
    ]  # fmt: skip
    try:
        return _grava_imagem(comando, destino, "extrair o quadro")
    except subprocess.CalledProcessError as erro:
        raise SilenceError(f"ffmpeg falhou ao extrair quadro: {erro.stderr[-300:]}") from erro


def gera_capa(quadro: Path, titulo: str, destino: Path, ffmpeg: str = "ffmpeg") -> None:
    """Capa = quadro do meio com o título sobreposto."""
    pasta = destino.parent
    largura, altura = le_dimensoes(quadro, ffmpeg)
    (pasta / ARQUIVO_ASS_CAPA).write_text(_ass_capa(titulo, largura, altura), encoding="utf-8")
    comando = [
        ffmpeg, "-y", "-v", "error", "-i", str(quadro.resolve()),
        "-vf", f"ass={ARQUIVO_ASS_CAPA}", "-frames:v", "1", "-q:v", "2",
    ]  # fmt: skip
    try:
        if not _grava_imagem(comando, destino, "gerar a capa"):
            raise SilenceError("ffmpeg não gravou a capa")
    except subprocess.CalledProcessError as erro:
        raise SilenceError(f"ffmpeg falhou ao gerar capa: {erro.stderr[-300:]}") from erro

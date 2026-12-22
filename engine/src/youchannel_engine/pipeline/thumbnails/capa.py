"""Quadros sugeridos e capa com o título sobreposto (RF-20), sem rede.

Os quadros ficam em posições equidistantes do vídeo (20%, 50% e 80%). A capa é o quadro do
meio com o título em ASS (libass, o mesmo caminho das legendas). Chamadas ao FFmpeg usam lista
de argumentos e timeout, e o ASS roda com o diretório como cwd (sem escapar caminhos).
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from youchannel_engine.pipeline.edit.reframe import le_dimensoes
from youchannel_engine.pipeline.edit.silence import SilenceError, limite_de_tempo

FRACOES_DOS_QUADROS: tuple[float, ...] = (0.2, 0.5, 0.8)
QUADRO_TIMEOUT_S = 300.0
ARQUIVO_ASS_CAPA = "capa.ass"
FONTE = "Arial"
TAMANHO_TITULO = 96


def instantes_dos_quadros(duracao_s: float) -> list[float]:
    """Tempos dos quadros sugeridos: equidistantes e dentro do vídeo."""
    return [round(duracao_s * fracao, 3) for fracao in FRACOES_DOS_QUADROS]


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


def extrai_quadro(video: Path, instante: float, destino: Path, ffmpeg: str = "ffmpeg") -> None:
    comando = [
        ffmpeg, "-y", "-v", "error", "-ss", f"{instante:.3f}", "-i", str(video.resolve()),
        "-frames:v", "1", "-q:v", "2", destino.name,
    ]  # fmt: skip
    try:
        with limite_de_tempo("extrair o quadro"):
            subprocess.run(
                comando, cwd=destino.parent, check=True, timeout=QUADRO_TIMEOUT_S,
                capture_output=True, text=True, encoding="utf-8", errors="replace",
            )  # fmt: skip
    except subprocess.CalledProcessError as erro:
        raise SilenceError(f"ffmpeg falhou ao extrair quadro: {erro.stderr[-300:]}") from erro


def gera_capa(quadro: Path, titulo: str, destino: Path, ffmpeg: str = "ffmpeg") -> None:
    """Capa = quadro do meio com o título sobreposto."""
    pasta = destino.parent
    largura, altura = le_dimensoes(quadro, ffmpeg)
    (pasta / ARQUIVO_ASS_CAPA).write_text(_ass_capa(titulo, largura, altura), encoding="utf-8")
    comando = [
        ffmpeg, "-y", "-v", "error", "-i", str(quadro.resolve()),
        "-vf", f"ass={ARQUIVO_ASS_CAPA}", "-frames:v", "1", "-q:v", "2", destino.name,
    ]  # fmt: skip
    try:
        with limite_de_tempo("gerar a capa"):
            subprocess.run(
                comando, cwd=pasta, check=True, timeout=QUADRO_TIMEOUT_S,
                capture_output=True, text=True, encoding="utf-8", errors="replace",
            )  # fmt: skip
    except subprocess.CalledProcessError as erro:
        raise SilenceError(f"ffmpeg falhou ao gerar capa: {erro.stderr[-300:]}") from erro

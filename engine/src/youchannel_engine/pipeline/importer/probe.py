"""Leitura de metadados com ffprobe (RN-13).

Sempre com lista de argumentos (sem `shell=True`) e com timeout (code-style.md).
"""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from youchannel_engine.pipeline.edit.reframe import dimensoes_giradas, rotacao_da_faixa
from youchannel_engine.pipeline.importer.messages import (
    MOTIVO_NAO_E_MIDIA,
    MOTIVO_TEMPO_ESGOTADO,
)

PROBE_TIMEOUT_S = 60.0


@dataclass(frozen=True, slots=True)
class MediaInfo:
    duration_ms: int | None
    width: int | None
    height: int | None
    has_video: bool


class ProbeError(Exception):
    """O arquivo não pôde ser lido como mídia. `motivo` é o texto mostrado ao usuário."""

    def __init__(self, motivo: str) -> None:
        super().__init__(motivo)
        self.motivo = motivo


def probe_media(
    caminho: Path, ffprobe: str = "ffprobe", timeout: float = PROBE_TIMEOUT_S
) -> MediaInfo:
    argumentos = [
        ffprobe,
        "-v",
        "error",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(caminho),
    ]
    try:
        resultado = subprocess.run(
            argumentos,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
            stdin=subprocess.DEVNULL,
        )
    except subprocess.TimeoutExpired as exc:
        raise ProbeError(MOTIVO_TEMPO_ESGOTADO) from exc
    if resultado.returncode != 0:
        raise ProbeError(MOTIVO_NAO_E_MIDIA)
    try:
        dados: dict[str, Any] = json.loads(resultado.stdout)
    except json.JSONDecodeError as exc:
        raise ProbeError(MOTIVO_NAO_E_MIDIA) from exc
    return _interpreta(dados)


def _interpreta(dados: dict[str, Any]) -> MediaInfo:
    formato = dados.get("format") or {}
    duracao = _duracao_ms(formato.get("duration"))
    # Capa de álbum em áudio aparece como faixa de vídeo marcada "attached_pic": não é vídeo.
    faixas = [
        faixa
        for faixa in dados.get("streams") or []
        if faixa.get("codec_type") == "video"
        and not (faixa.get("disposition") or {}).get("attached_pic")
    ]
    if not faixas:
        return MediaInfo(duration_ms=duracao, width=None, height=None, has_video=False)
    primeira = faixas[0]
    largura = _inteiro(primeira.get("width"))
    altura = _inteiro(primeira.get("height"))
    if largura is not None and altura is not None:
        largura, altura = dimensoes_giradas(largura, altura, rotacao_da_faixa(primeira))
    return MediaInfo(duration_ms=duracao, width=largura, height=altura, has_video=True)


def _duracao_ms(valor: object) -> int | None:
    if valor is None:
        return None
    try:
        return round(float(str(valor)) * 1000)
    except ValueError:
        return None


def _inteiro(valor: object) -> int | None:
    return int(valor) if isinstance(valor, int) else None

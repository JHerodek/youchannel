"""Varredura de arquivos e pastas dos caminhos recebidos (RF-01: pastas recursivas)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from youchannel_engine.pipeline.importer.messages import MOTIVO_CAMINHO_INEXISTENTE


@dataclass(frozen=True, slots=True)
class Ignorado:
    """Arquivo que a importação deixou de fora, com o motivo mostrado ao usuário."""

    caminho: str
    motivo: str


def descobrir(caminhos: Sequence[str]) -> tuple[list[Path], list[Ignorado]]:
    """Expande pastas (recursivamente) e lista os arquivos, sem repetir nenhum."""
    encontrados: dict[str, Path] = {}
    ignorados: list[Ignorado] = []
    for texto in caminhos:
        caminho = Path(texto)
        if caminho.is_dir():
            for arquivo in sorted(caminho.rglob("*")):
                if arquivo.is_file():
                    encontrados.setdefault(str(arquivo), arquivo)
        elif caminho.is_file():
            encontrados.setdefault(str(caminho), caminho)
        else:
            ignorados.append(Ignorado(texto, MOTIVO_CAMINHO_INEXISTENTE))
    return list(encontrados.values()), ignorados

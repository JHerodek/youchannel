"""Importação: um item por vídeo válido e um registro por arquivo ignorado (RF-01, RN-13).

Limites de RNF-12: vídeo acima de 15 min ou 2 GB entra com aviso, sem bloquear.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import Engine
from sqlalchemy.orm import Session

from youchannel_engine.db.models import Item
from youchannel_engine.pipeline.importer.discovery import Ignorado, descobrir
from youchannel_engine.pipeline.importer.messages import (
    MOTIVO_ERRO_DE_LEITURA,
    MOTIVO_SEM_FAIXA_DE_VIDEO,
)
from youchannel_engine.pipeline.importer.probe import MediaInfo, ProbeError

ITEM_IMPORTADO = "importado"
LIMITE_DURACAO_MS = 15 * 60 * 1000
LIMITE_TAMANHO_BYTES = 2 * 1024**3
AVISO_DURACAO_ACIMA = "duracao_acima_de_15_min"
AVISO_TAMANHO_ACIMA = "tamanho_acima_de_2_gb"
_TAMANHO_DO_BLOCO = 1024 * 1024

Sonda = Callable[[Path], MediaInfo]
Progresso = Callable[[int, int], None]


@dataclass(frozen=True, slots=True)
class ResultadoImportacao:
    item_ids: list[int]
    ignorados: list[Ignorado]


def importar_caminhos(
    engine: Engine,
    caminhos: Sequence[str],
    sonda: Sonda,
    progresso: Progresso | None = None,
) -> ResultadoImportacao:
    arquivos, ignorados = descobrir(caminhos)
    item_ids: list[int] = []
    total = len(arquivos)
    with Session(engine) as session:
        for feitos, arquivo in enumerate(arquivos):
            if progresso is not None:
                progresso(feitos, total)
            resultado = _importa_um(arquivo, sonda)
            if isinstance(resultado, Ignorado):
                ignorados.append(resultado)
                continue
            session.add(resultado)
            # Commit por item: o lock de escrita do SQLite dura só o INSERT. Com a transação
            # aberta durante o lote, o progresso do próprio job (outra conexão) travaria.
            session.commit()
            item_ids.append(resultado.id)
    if progresso is not None:
        progresso(total, total)
    return ResultadoImportacao(item_ids=item_ids, ignorados=ignorados)


def _importa_um(arquivo: Path, sonda: Sonda) -> Item | Ignorado:
    caminho = str(arquivo)
    try:
        info = sonda(arquivo)
    except ProbeError as exc:
        return Ignorado(caminho, exc.motivo)
    if not info.has_video:
        return Ignorado(caminho, MOTIVO_SEM_FAIXA_DE_VIDEO)
    try:
        tamanho = arquivo.stat().st_size
        digest = _sha256(arquivo)
    except OSError:
        return Ignorado(caminho, MOTIVO_ERRO_DE_LEITURA)
    return Item(
        source_path=caminho,
        file_hash=digest,
        duration_ms=info.duration_ms,
        width=info.width,
        height=info.height,
        state=ITEM_IMPORTADO,
        warnings=_avisos(info.duration_ms, tamanho),
        created_at=datetime.now(UTC),
    )


def _avisos(duracao_ms: int | None, tamanho: int) -> list[str]:
    avisos: list[str] = []
    if duracao_ms is not None and duracao_ms > LIMITE_DURACAO_MS:
        avisos.append(AVISO_DURACAO_ACIMA)
    if tamanho > LIMITE_TAMANHO_BYTES:
        avisos.append(AVISO_TAMANHO_ACIMA)
    return avisos


def _sha256(arquivo: Path) -> str:
    digest = hashlib.sha256()
    with arquivo.open("rb") as origem:
        while bloco := origem.read(_TAMANHO_DO_BLOCO):
            digest.update(bloco)
    return digest.hexdigest()

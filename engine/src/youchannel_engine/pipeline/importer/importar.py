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

from youchannel_engine.db.models import Item, Job
from youchannel_engine.pipeline.importer.discovery import Ignorado, descobrir
from youchannel_engine.pipeline.importer.messages import (
    MOTIVO_ERRO_DE_LEITURA,
    MOTIVO_SEM_FAIXA_DE_VIDEO,
)
from youchannel_engine.pipeline.importer.probe import MediaInfo, ProbeError

ITEM_IMPORTADO = "importado"
# Chave do resultado do job com os itens já criados por ele (caminho → id do item).
ITENS_POR_CAMINHO = "items_by_path"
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
    itens_por_caminho: dict[str, int]


def importar_caminhos(
    engine: Engine,
    caminhos: Sequence[str],
    sonda: Sonda,
    progresso: Progresso | None = None,
    job_id: int | None = None,
) -> ResultadoImportacao:
    """Com `job_id`, anota no job cada item criado e, na reexecução, não o cria de novo."""
    arquivos, ignorados = descobrir(caminhos)
    total = len(arquivos)
    with Session(engine) as session:
        criados = _ja_criados(session, job_id)
        session.commit()
        for feitos, arquivo in enumerate(arquivos):
            if progresso is not None:
                progresso(feitos, total)
            if str(arquivo) in criados:
                continue
            resultado = _importa_um(arquivo, sonda)
            if isinstance(resultado, Ignorado):
                ignorados.append(resultado)
                continue
            session.add(resultado)
            session.flush()
            criados[str(arquivo)] = resultado.id
            _anota(session, job_id, criados)
            # Commit por item: o lock de escrita do SQLite dura só o INSERT. Com a transação
            # aberta durante o lote, o progresso do próprio job (outra conexão) travaria.
            session.commit()
    if progresso is not None:
        progresso(total, total)
    # Inclui o item cujo arquivo sumiu antes da reexecução: ele também precisa seguir a fila.
    return ResultadoImportacao(
        item_ids=list(criados.values()), ignorados=ignorados, itens_por_caminho=criados
    )


def _ja_criados(session: Session, job_id: int | None) -> dict[str, int]:
    job = None if job_id is None else session.get(Job, job_id)
    if job is None or job.result is None:
        return {}
    return dict(job.result.get(ITENS_POR_CAMINHO, {}))


def _anota(session: Session, job_id: int | None, criados: dict[str, int]) -> None:
    """Na mesma transação do item: ou os dois ficam gravados, ou nenhum."""
    job = None if job_id is None else session.get(Job, job_id)
    if job is not None:
        job.result = {**(job.result or {}), ITENS_POR_CAMINHO: dict(criados)}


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

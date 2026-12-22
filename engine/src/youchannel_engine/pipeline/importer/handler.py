"""Handler do job `importar`: lê o payload, importa e grava o resultado no job."""

from __future__ import annotations

from functools import partial
from typing import Any

from sqlalchemy import Engine

from youchannel_engine.jobs.worker import Handler, JobContext
from youchannel_engine.pipeline.importer.importar import (
    ITENS_POR_CAMINHO,
    Sonda,
    importar_caminhos,
)
from youchannel_engine.pipeline.importer.probe import probe_media


def criar_handler_importar(
    engine: Engine, ffprobe: str = "ffprobe", sonda: Sonda | None = None
) -> Handler:
    sonda_efetiva: Sonda = sonda if sonda is not None else partial(probe_media, ffprobe=ffprobe)

    def importar(ctx: JobContext) -> None:
        caminhos = _caminhos(ctx.payload)

        def progresso(feitos: int, total: int) -> None:
            # 0 a 100 com a importação: a conclusão grava 100 ao final.
            ctx.report_progress(100 if total == 0 else min(100, feitos * 100 // total))

        resultado = importar_caminhos(engine, caminhos, sonda_efetiva, progresso, job_id=ctx.job_id)
        ctx.set_result(
            {
                "imported": len(resultado.item_ids),
                "item_ids": resultado.item_ids,
                ITENS_POR_CAMINHO: resultado.itens_por_caminho,
                "ignored": [
                    {"path": ignorado.caminho, "reason": ignorado.motivo}
                    for ignorado in resultado.ignorados
                ],
            }
        )

    return importar


def _caminhos(payload: dict[str, Any] | None) -> list[str]:
    brutos = (payload or {}).get("paths")
    if not isinstance(brutos, list) or not all(isinstance(caminho, str) for caminho in brutos):
        # Erro de contrato, não é falha temporária: o job falha de vez e o log registra.
        raise ValueError("payload do job importar sem a lista 'paths'")
    return brutos

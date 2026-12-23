"""Handler do reenquadramento 9:16 na cadeia de edição (RF-19, F4-T06)."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from youchannel_engine.db.models import Derivative
from youchannel_engine.jobs.cleanup import item_encerrado
from youchannel_engine.jobs.errors import TemporaryJobError
from youchannel_engine.jobs.worker import Handler, JobContext
from youchannel_engine.pipeline.edit.etapas import (
    DERIVADO_DA_ETAPA,
    ETAPA_REENQUADRAMENTO,
    etapa_ativa,
    mesmo_arquivo,
    preparar_pasta,
    recusar_sobrescrever_bruto,
    remove_derivados,
    video_de_entrada,
)
from youchannel_engine.pipeline.edit.reframe import reenquadrar
from youchannel_engine.pipeline.edit.silence import SilenceError

DERIVADO_REENQUADRADO = DERIVADO_DA_ETAPA[ETAPA_REENQUADRAMENTO]


def criar_handler_reenquadrar(
    engine: Engine, pasta_derivados: Path, ffmpeg: str = "ffmpeg"
) -> Handler:
    def reenquadrar_item(ctx: JobContext) -> None:
        if ctx.item_id is None:
            raise ValueError("job reenquadrar sem item")
        if item_encerrado(engine, ctx.item_id):
            ctx.set_result({"reenquadrado": False, "motivo": "item encerrado"})
            return
        if not etapa_ativa(engine, ctx.item_id, ETAPA_REENQUADRAMENTO):
            _remove_derivados(engine, ctx.item_id, pasta_derivados)
            ctx.set_result({"reenquadrado": False, "motivo": "etapa desligada"})
            return

        origem = video_de_entrada(engine, ctx.item_id, ETAPA_REENQUADRAMENTO)
        preparar_pasta(pasta_derivados)
        destino = pasta_derivados / f"item-{ctx.item_id}-9x16.mp4"
        recusar_sobrescrever_bruto(engine, ctx.item_id, destino)
        ctx.report_progress(10)
        try:
            resultado = reenquadrar(origem, destino, ffmpeg)
        except SilenceError as erro:
            raise TemporaryJobError(str(erro)) from erro

        with Session(engine) as session:
            # Pasta de trabalho trocada: o arquivo substituído sai da pasta anterior (RF-22).
            substituidos = [
                a
                for a in _antigos(session, ctx.item_id)
                if not mesmo_arquivo(Path(a.path), destino)
            ]
            remove_derivados(session, substituidos, pasta_derivados)
            _substitui(session, ctx.item_id, destino)
            session.commit()
        ctx.set_result({"reenquadrado": True, "com_rosto": resultado.com_rosto})

    return reenquadrar_item


def _substitui(session: Session, item_id: int, destino: Path) -> None:
    for antigo in _antigos(session, item_id):
        session.delete(antigo)
    session.add(
        Derivative(
            item_id=item_id,
            kind=DERIVADO_REENQUADRADO,
            path=str(destino),
            params={"formato": "9:16", "largura": 1080, "altura": 1920},
        )
    )


def _remove_derivados(engine: Engine, item_id: int, pasta_derivados: Path) -> None:
    with Session(engine) as session:
        remove_derivados(session, _antigos(session, item_id), pasta_derivados)


def _antigos(session: Session, item_id: int) -> list[Derivative]:
    return list(
        session.scalars(
            select(Derivative).where(
                Derivative.item_id == item_id, Derivative.kind == DERIVADO_REENQUADRADO
            )
        ).all()
    )

"""Handler das legendas queimadas na cadeia de edição (RF-17, F4-T06)."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from youchannel_engine.db.models import Derivative, Item
from youchannel_engine.jobs.cleanup import item_encerrado
from youchannel_engine.jobs.errors import TemporaryJobError
from youchannel_engine.jobs.worker import Handler, JobContext
from youchannel_engine.pipeline.edit.captions import (
    blocos_de_legenda,
    palavras_da_transcricao,
    queima_legendas,
)
from youchannel_engine.pipeline.edit.etapas import (
    DERIVADO_DA_ETAPA,
    ETAPA_LEGENDAS,
    etapa_ativa,
    mesmo_arquivo,
    preparar_pasta,
    recusar_sobrescrever_bruto,
    remove_derivados,
    segmentos_da_edicao,
    video_de_entrada,
)
from youchannel_engine.pipeline.edit.silence import SilenceError

DERIVADO_LEGENDADO = DERIVADO_DA_ETAPA[ETAPA_LEGENDAS]


def criar_handler_legendar(
    engine: Engine, pasta_derivados: Path, ffmpeg: str = "ffmpeg"
) -> Handler:
    def legendar(ctx: JobContext) -> None:
        if ctx.item_id is None:
            raise ValueError("job legendar sem item")
        if item_encerrado(engine, ctx.item_id):
            ctx.set_result({"legendado": False, "motivo": "item encerrado"})
            return
        if not etapa_ativa(engine, ctx.item_id, ETAPA_LEGENDAS):
            _remove_derivados(engine, ctx.item_id, pasta_derivados)
            ctx.set_result({"legendado": False, "motivo": "etapa desligada"})
            return

        blocos = blocos_de_legenda(
            palavras_da_transcricao(segmentos_da_edicao(engine, ctx.item_id))
        )
        if not blocos:
            _remove_derivados(engine, ctx.item_id, pasta_derivados)
            ctx.set_result({"legendado": False, "motivo": "sem transcrição"})
            return

        origem = video_de_entrada(engine, ctx.item_id, ETAPA_LEGENDAS)
        preparar_pasta(pasta_derivados)
        destino = pasta_derivados / f"item-{ctx.item_id}-legendado.mp4"
        recusar_sobrescrever_bruto(engine, ctx.item_id, destino)
        ctx.report_progress(10)
        try:
            queima_legendas(origem, blocos, destino, ffmpeg, _duracao_s(engine, ctx.item_id))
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
            for antigo in _antigos(session, ctx.item_id):
                session.delete(antigo)
            session.add(
                Derivative(
                    item_id=ctx.item_id,
                    kind=DERIVADO_LEGENDADO,
                    path=str(destino),
                    params={"blocos": len(blocos)},
                )
            )
            session.commit()
        ctx.set_result({"legendado": True, "blocos": len(blocos)})

    return legendar


def _duracao_s(engine: Engine, item_id: int) -> float | None:
    """Duração do bruto medida na importação: teto para o vídeo de entrada (o corte só encurta)."""
    with Session(engine) as session:
        item = session.get(Item, item_id)
        if item is None or item.duration_ms is None:
            return None
        return item.duration_ms / 1000


def _remove_derivados(engine: Engine, item_id: int, pasta_derivados: Path) -> None:
    with Session(engine) as session:
        remove_derivados(session, _antigos(session, item_id), pasta_derivados)


def _antigos(session: Session, item_id: int) -> list[Derivative]:
    return list(
        session.scalars(
            select(Derivative).where(
                Derivative.item_id == item_id, Derivative.kind == DERIVADO_LEGENDADO
            )
        ).all()
    )

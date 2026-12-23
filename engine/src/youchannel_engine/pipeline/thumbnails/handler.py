"""Handler do job `gerar_thumbnails`: grava 3 quadros sugeridos e a capa (RF-20).

Desligado por padrão (`thumbnails_enabled`). O título da capa é o título gerado para o YouTube
(RF-04). Os quadros e a capa viram derivados (`thumbnail` e `capa`) do item.
"""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from youchannel_engine.db.models import Derivative, Item, ItemMetadata
from youchannel_engine.jobs.cleanup import item_encerrado
from youchannel_engine.jobs.errors import TemporaryJobError
from youchannel_engine.jobs.worker import Handler, JobContext
from youchannel_engine.pipeline.edit.etapas import (
    ETAPA_QUADROS,
    etapa_ativa,
    mesmo_arquivo,
    preparar_pasta,
    remove_derivados,
    video_final,
)
from youchannel_engine.pipeline.edit.reframe import le_cabecalho
from youchannel_engine.pipeline.edit.silence import SilenceError
from youchannel_engine.pipeline.thumbnails.capa import (
    extrai_quadro,
    gera_capa,
    instantes_dos_quadros,
    le_duracao_do_video,
)

DERIVADO_QUADRO = "thumbnail"
DERIVADO_CAPA = "capa"
REDE_DO_TITULO = "youtube"
MARCA_DO_ITEM = "thumbnails"


def criar_handler_thumbnails(engine: Engine, pasta: Path, ffmpeg: str = "ffmpeg") -> Handler:
    def gerar(ctx: JobContext) -> None:
        if ctx.item_id is None:
            raise ValueError("job gerar_thumbnails sem item")
        if item_encerrado(engine, ctx.item_id):
            ctx.set_result({"gerado": False, "motivo": "item encerrado"})
            return
        pasta_item = pasta / f"{MARCA_DO_ITEM}-{ctx.item_id}"
        if not etapa_ativa(engine, ctx.item_id, ETAPA_QUADROS):
            _remove_derivados(engine, ctx.item_id, pasta_item)
            ctx.set_result({"gerado": False, "motivo": "etapa desligada"})
            return
        with Session(engine) as session:
            item = session.get(Item, ctx.item_id)
            if item is None:
                raise LookupError(f"item {ctx.item_id} não existe")
            meta = session.scalars(
                select(ItemMetadata).where(
                    ItemMetadata.item_id == ctx.item_id,
                    ItemMetadata.network == REDE_DO_TITULO,
                )
            ).first()
            titulo = meta.title if meta is not None else ""
        if not titulo:
            ctx.set_result({"gerado": False, "motivo": "sem título para a capa"})
            return
        origem = video_final(engine, ctx.item_id)

        preparar_pasta(pasta_item)
        ctx.report_progress(10)
        try:
            cabecalho = le_cabecalho(origem, ffmpeg)
            duracao = le_duracao_do_video(origem, cabecalho.duracao, ffmpeg)
            quadros: list[tuple[int, float, Path]] = []  # (posição, instante, arquivo)
            for posicao, instante in enumerate(instantes_dos_quadros(duracao), start=1):
                destino = pasta_item / f"quadro-{posicao}.jpg"
                if extrai_quadro(origem, instante, destino, ffmpeg):
                    quadros.append((posicao, instante, destino))
            if not quadros:
                raise SilenceError("nenhum quadro pôde ser extraído da faixa de vídeo")
            _, instante_da_capa, quadro_da_capa = quadros[len(quadros) // 2]
            capa = pasta_item / "capa.jpg"
            gera_capa(quadro_da_capa, titulo, capa, ffmpeg)
        except SilenceError as erro:
            raise TemporaryJobError(str(erro)) from erro

        with Session(engine) as session:
            # Pasta de trabalho trocada: os arquivos substituídos saem da pasta anterior (RF-22).
            substituidos = [
                a
                for a in _antigos(session, ctx.item_id)
                if not mesmo_arquivo(Path(a.path).parent, pasta_item)
            ]
            remove_derivados(session, substituidos, pasta_item)
            for antigo in _antigos(session, ctx.item_id):
                session.delete(antigo)
            for posicao, instante, quadro in quadros:
                session.add(
                    Derivative(
                        item_id=ctx.item_id,
                        kind=DERIVADO_QUADRO,
                        path=str(quadro),
                        params={"tempo_s": instante, "posicao": posicao},
                    )
                )
            session.add(
                Derivative(
                    item_id=ctx.item_id,
                    kind=DERIVADO_CAPA,
                    path=str(capa),
                    params={"titulo": titulo, "tempo_s": instante_da_capa},
                )
            )
            session.commit()
        ctx.set_result({"gerado": True, "quadros": len(quadros), "capa": str(capa)})

    return gerar


def _remove_derivados(engine: Engine, item_id: int, pasta_item: Path) -> None:
    with Session(engine) as session:
        remove_derivados(session, _antigos(session, item_id), pasta_item)


def _antigos(session: Session, item_id: int) -> list[Derivative]:
    return list(
        session.scalars(
            select(Derivative).where(
                Derivative.item_id == item_id,
                Derivative.kind.in_([DERIVADO_QUADRO, DERIVADO_CAPA]),
            )
        ).all()
    )

"""Handler do job `cortar_silencios`: corta os silêncios do bruto e reajusta a transcrição (RF-18).

Etapa desligada por configuração: o job conclui sem criar derivado, e o encadeamento segue
para os metadados. O derivado guarda a transcrição reajustada em `Derivative.params` (EF
decisão do usuário, F4-T01); a transcrição do bruto fica intacta.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from youchannel_engine import settings_store
from youchannel_engine.db.models import Derivative, Item, Transcript
from youchannel_engine.jobs.cleanup import item_encerrado
from youchannel_engine.jobs.errors import TemporaryJobError
from youchannel_engine.jobs.worker import Handler, JobContext
from youchannel_engine.pipeline.edit.etapas import (
    ETAPA_CORTE,
    e_video_bruto,
    etapa_ativa,
    mesmo_arquivo,
    preparar_pasta,
    recusar_sobrescrever_bruto,
    remove_derivados,
)
from youchannel_engine.pipeline.edit.silence import (
    SilenceError,
    cortar_silencios,
    detectar_silencios,
    intervalos_de_fala,
    remapear_segmentos,
)

DERIVADO_CORTE = "corte"
MINIMO_DE_FALA_S = 0.1


_log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class ConfigSilencio:
    limiar_db: float
    duracao_min_s: float


def _configuracao(engine: Engine) -> ConfigSilencio:
    return ConfigSilencio(
        limiar_db=float(settings_store.valor(engine, "silence_threshold_db")),
        duracao_min_s=float(settings_store.valor(engine, "silence_min_duration_s")),
    )


def _remove_derivados_de_corte(
    session: Session, item_id: int, source: Path, manter: Path | None
) -> None:
    """Apaga derivados de corte anteriores. Nunca apaga o bruto (RN-05)."""
    antigos = session.scalars(
        select(Derivative).where(Derivative.item_id == item_id, Derivative.kind == DERIVADO_CORTE)
    ).all()
    for antigo in antigos:
        caminho = Path(antigo.path)
        if (
            caminho != source
            and (manter is None or not mesmo_arquivo(caminho, manter))
            and not e_video_bruto(session, caminho)
        ):
            # Sem a pasta (disco ou rede offline), a ausência não prova que o arquivo saiu, e o
            # corte antigo continuaria valendo como vídeo final: o job tenta de novo
            # (RF-21, FC21-T02).
            if not caminho.parent.is_dir():
                _log.warning("edit: folder unavailable, retrying later for %s", caminho)
                raise TemporaryJobError(f"pasta de derivados indisponível: {caminho.parent}")
            caminho.unlink(missing_ok=True)
        session.delete(antigo)


def _descarta_derivados_de_corte(
    engine: Engine, item_id: int, source: Path, pasta_derivados: Path
) -> None:
    """Remove linhas e arquivos de corte com a etapa desligada. Nunca apaga o bruto (RN-05)."""
    with Session(engine) as session:
        antigos = session.scalars(
            select(Derivative).where(
                Derivative.item_id == item_id, Derivative.kind == DERIVADO_CORTE
            )
        ).all()
        remove_derivados(session, antigos, pasta_derivados, preservar=source)


def criar_handler_cortar_silencios(
    engine: Engine, pasta_derivados: Path, ffmpeg: str = "ffmpeg"
) -> Handler:
    def cortar(ctx: JobContext) -> None:
        if ctx.item_id is None:
            raise ValueError("job cortar_silencios sem item")
        if item_encerrado(engine, ctx.item_id):
            ctx.set_result({"cortado": False, "motivo": "item encerrado"})
            return
        config = _configuracao(engine)
        with Session(engine) as session:
            item = session.get(Item, ctx.item_id)
            if item is None:
                raise LookupError(f"item {ctx.item_id} não existe")
            origem = Path(item.source_path)
            transcricao = session.scalars(
                select(Transcript).where(Transcript.item_id == ctx.item_id)
            ).first()
            segmentos = list(transcricao.segments) if transcricao is not None else []
        if not etapa_ativa(engine, ctx.item_id, ETAPA_CORTE):
            _descarta_derivados_de_corte(engine, ctx.item_id, origem, pasta_derivados)
            ctx.set_result({"cortado": False, "motivo": "etapa desligada"})
            return

        ctx.report_progress(5)
        # Sem sessão aberta durante o FFmpeg: a chamada é longa e não deve segurar o SQLite.
        try:
            deteccao = detectar_silencios(origem, config.limiar_db, config.duracao_min_s, ffmpeg)
        except SilenceError as erro:
            raise TemporaryJobError(str(erro)) from erro
        fala = intervalos_de_fala(deteccao.duracao_s, deteccao.silencios)
        duracao_fala = sum(fim - inicio for inicio, fim in fala)
        if not deteccao.silencios or duracao_fala < MINIMO_DE_FALA_S:
            motivo = "sem silêncio" if not deteccao.silencios else "sem fala"
            with Session(engine) as session:
                _remove_derivados_de_corte(session, ctx.item_id, origem, None)
                session.commit()
            ctx.set_result({"cortado": False, "motivo": motivo})
            return

        preparar_pasta(pasta_derivados)
        destino = pasta_derivados / f"item-{ctx.item_id}-sem-silencios.mp4"
        recusar_sobrescrever_bruto(engine, ctx.item_id, destino)
        ctx.report_progress(30)
        try:
            cortar_silencios(origem, fala, destino, deteccao.tem_video, ffmpeg, deteccao.duracao_s)
        except SilenceError as erro:
            raise TemporaryJobError(str(erro)) from erro

        params = {
            "limiar_db": config.limiar_db,
            "duracao_min_s": config.duracao_min_s,
            "silencios": [list(par) for par in deteccao.silencios],
            "duracao_original_s": deteccao.duracao_s,
            "duracao_cortada_s": duracao_fala,
            "segments": remapear_segmentos(segmentos, fala),
        }
        with Session(engine) as session:
            _remove_derivados_de_corte(session, ctx.item_id, origem, destino)
            derivado = Derivative(
                item_id=ctx.item_id, kind=DERIVADO_CORTE, path=str(destino), params=params
            )
            session.add(derivado)
            session.commit()
            derivado_id = derivado.id
        ctx.set_result(
            {
                "cortado": True,
                "derivative_id": derivado_id,
                "removido_s": round(deteccao.duracao_s - duracao_fala, 3),
            }
        )

    return cortar

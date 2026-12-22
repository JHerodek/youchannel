"""Job `metadados`: gera os metadados das redes de destino e grava em `item_metadata` (RF-04).

Texto escrito ou editado pelo usuário vence: o que o LLM gerar para aquela rede é descartado,
sem registro de sugestão (R12-43).
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import cast

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from youchannel_engine import review, settings_store
from youchannel_engine.db.models import Item, ItemMetadata, Setting, Transcript
from youchannel_engine.jobs.errors import QuotaExceededError, TemporaryJobError
from youchannel_engine.jobs.queue import PAYLOAD_REPETIDO
from youchannel_engine.jobs.worker import Handler, JobContext
from youchannel_engine.pipeline.metadata.generate import gerar_metadados
from youchannel_engine.pipeline.metadata.limits import adjust_to_limits
from youchannel_engine.pipeline.metadata.types import (
    NETWORKS,
    InvalidLLMOutputError,
    LLMClient,
    Network,
    NetworkMetadata,
)
from youchannel_engine.scheduler.dispatch import JobEmExecucaoError

SETTING_METADATA_LANGUAGE = "metadata_language"
LANGUAGE_AUTO = "auto"
ITEM_TRANSCRITO = "transcrito"
ESPERA_DO_ENVIO = timedelta(minutes=1)


def _redes_do_payload(payload: object) -> list[Network]:
    if not isinstance(payload, dict):
        raise ValueError("job metadados sem payload")
    redes = payload.get("networks")
    if not isinstance(redes, list) or not redes:
        raise ValueError("job metadados precisa de 'networks' não vazio")
    invalidas = [r for r in redes if r not in NETWORKS]
    if invalidas:
        raise ValueError(f"redes desconhecidas: {invalidas}")
    return cast(list[Network], list(dict.fromkeys(redes)))


def _idioma(engine: Engine, idioma_da_transcricao: str) -> str:
    with Session(engine) as session:
        setting = session.get(Setting, SETTING_METADATA_LANGUAGE)
    if setting is None or setting.value in ("", LANGUAGE_AUTO):
        return idioma_da_transcricao
    return setting.value


def _espera_o_envio() -> QuotaExceededError:
    """Envio em andamento: o job espera, sem gastar tentativa, e o texto não muda (R12-30)."""
    return QuotaExceededError(
        "publicação em andamento", retry_at=datetime.now(UTC) + ESPERA_DO_ENVIO
    )


def _texto_mudou(linha: ItemMetadata | None, novo: NetworkMetadata) -> bool:
    if linha is None:
        return True
    atual = (linha.title, linha.description, linha.hashtags, linha.tags)
    return atual != (novo.title, novo.description, novo.hashtags, novo.tags)


def criar_handler_metadados(engine: Engine, client_factory: Callable[[], LLMClient]) -> Handler:
    """`client_factory` entrega o cliente do LLM já com a chave; a chave nunca vai ao payload."""

    def metadados(ctx: JobContext) -> None:
        if ctx.item_id is None:
            raise ValueError("job metadados sem item")
        redes = _redes_do_payload(ctx.payload)
        with Session(engine) as session:
            item = session.get(Item, ctx.item_id)
            if item is None:
                raise LookupError(f"item {ctx.item_id} não existe")
            # Retomada após queda num item que já avançou (R12-26): não regenera. Só o
            # "Repetir" do usuário regenera.
            repetido = bool(ctx.payload and ctx.payload.get(PAYLOAD_REPETIDO))
            if not repetido and item.state != ITEM_TRANSCRITO:
                existentes = select(ItemMetadata.id).where(ItemMetadata.item_id == ctx.item_id)
                if session.scalars(existentes.limit(1)).first() is not None:
                    ctx.set_result({"networks": redes, "skipped": True})
                    return
            # No modo revisão, texto novo num item aprovado exige nova aprovação (R12-30).
            exige_revisao = settings_store.valor(engine, "review_mode") != "automatico"
            aprovado = item.state == review.ITEM_APROVADO
            if exige_revisao and aprovado and review.envio_em_andamento(session, ctx.item_id):
                raise _espera_o_envio()
            transcricao = session.query(Transcript).filter_by(item_id=ctx.item_id).one_or_none()
            if transcricao is None:
                raise ValueError("item sem transcrição: transcreva antes")
            titulo_original = Path(item.source_path).name
            texto = transcricao.text
            idioma_base = transcricao.language
        idioma = _idioma(engine, idioma_base)
        ctx.report_progress(10)
        # Sem sessão aberta durante a chamada ao LLM: ela pode demorar.
        try:
            resultado = gerar_metadados(client_factory(), redes, idioma, titulo_original, texto)
        except InvalidLLMOutputError as erro:
            raise TemporaryJobError(str(erro)) from erro
        ctx.report_progress(90)
        # Lido antes da sessão de escrita: a consulta abre outra conexão.
        exige_revisao = settings_store.valor(engine, "review_mode") != "automatico"
        with Session(engine) as session:
            review.trava_o_item(session, ctx.item_id)
            manuais = set(
                session.scalars(
                    select(ItemMetadata.network).where(
                        ItemMetadata.item_id == ctx.item_id, ItemMetadata.manual
                    )
                )
            )
            novos = {rede: bruto for rede, bruto in resultado.items() if rede not in manuais}
            # Atualiza a linha em vez de recriá-la: as publicações apontam para o id dela (R12-26).
            linhas = {
                linha.network: linha
                for linha in session.scalars(
                    select(ItemMetadata).where(ItemMetadata.item_id == ctx.item_id)
                )
            }
            ajustes = {rede: adjust_to_limits(rede, bruto) for rede, bruto in novos.items()}
            # Mesma transação da troca do texto: volta à Revisão e cancela o que não saiu.
            manter: set[str] = set()
            if exige_revisao and novos:
                item = session.get_one(Item, ctx.item_id)
                if item.state == review.ITEM_APROVADO:
                    mudadas: set[str] = {
                        rede
                        for rede, ajuste in ajustes.items()
                        if _texto_mudou(linhas.get(rede), ajuste.metadata)
                    }
                    manter = review.textos_aprovados_a_manter(session, ctx.item_id, mudadas)
                if not manter:
                    try:
                        manter = review.devolve_para_revisao(session, ctx.item_id)
                    except JobEmExecucaoError as erro:
                        session.rollback()
                        raise _espera_o_envio() from erro
                    # Depois do cancelamento: a conta cancelada volta a faltar (R12-42).
                    manter |= review.redes_ja_publicadas(session, ctx.item_id)
            # Idempotente: uma retentativa substitui os metadados anteriores das mesmas redes.
            for rede, ajuste in ajustes.items():
                if rede in manter:
                    continue
                meta = ajuste.metadata
                linha = linhas.get(rede)
                if linha is None:
                    linha = ItemMetadata(item_id=ctx.item_id, network=rede)
                    session.add(linha)
                linha.title = meta.title
                linha.description = meta.description
                linha.hashtags = meta.hashtags
                linha.tags = meta.tags
                linha.adjusted = ajuste.adjusted
                linha.created_at = datetime.now(UTC)
            session.commit()
        ctx.set_result({"networks": redes, "language": idioma})

    return metadados

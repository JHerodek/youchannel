"""Job `analisar_comentarios`: classifica os comentários novos e atualiza os temas (RF-33, RN-18).

- Só comentários sem classificação entram; sem novos e com os temas em dia, o LLM não é chamado
  (análise semanal, RF-33).
- Se a chamada de temas falhou, a próxima execução refaz só os temas (FL-05, RN-06); os da última
  análise válida ficam até lá.
- Uma análise por vez: a segunda espera e só vê o que a primeira deixou sem classificar, para
  não repetir chamadas ao LLM.
- A análise semanal respeita a configuração (ligada por padrão); "Analisar agora" roda sempre.
- Resposta do LLM inválida vira falha temporária (RN-06), como nos metadados.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from youchannel_engine.comments.analysis.analise import (
    CATEGORIA_DE_TEMA,
    EXEMPLOS_POR_TEMA,
    interpreta_classificacao,
    interpreta_temas,
    prompt_de_classificacao,
    prompt_de_temas,
)
from youchannel_engine.db.models import ClassificacaoDoComentario, Comentario, Setting, TemaSugerido
from youchannel_engine.jobs.errors import TemporaryJobError
from youchannel_engine.jobs.worker import Handler, JobContext
from youchannel_engine.pipeline.metadata.types import InvalidLLMOutputError, LLMClient

KIND_ANALISAR_COMENTARIOS = "analisar_comentarios"
SETTING_ANALISE_SEMANAL = "comments_weekly_analysis"
SETTING_TEMAS_ANALISADOS_EM = "comments_themes_analyzed_at"
TAMANHO_DO_LOTE = 50
# Compartilhada pelos handlers manual e semanal: os workers são threads do mesmo processo.
_UMA_ANALISE_POR_VEZ = threading.Lock()


def _agora_utc() -> datetime:
    return datetime.now(UTC)


def analise_semanal_ligada(session: Session) -> bool:
    """Ligada por padrão; só desliga com o valor "desligada" nas Configurações."""
    registro = session.get(Setting, SETTING_ANALISE_SEMANAL)
    return registro is None or registro.value != "desligada"


def temas_pendentes(session: Session) -> bool:
    """Há pedido de tema classificado depois da última análise de temas concluída?"""
    ultimo_pedido = session.scalar(
        select(func.max(ClassificacaoDoComentario.analisado_em)).where(
            ClassificacaoDoComentario.categoria == CATEGORIA_DE_TEMA
        )
    )
    if ultimo_pedido is None:
        return False
    marca = session.get(Setting, SETTING_TEMAS_ANALISADOS_EM)
    # A marca vale mesmo sem tema nenhum; bancos anteriores a ela só têm a data dos temas.
    analisados_em = (
        datetime.fromisoformat(marca.value)
        if marca is not None
        else session.scalar(select(func.max(TemaSugerido.analisado_em)))
    )
    return analisados_em is None or ultimo_pedido > analisados_em


def contagem_por_categoria(session: Session) -> dict[str, int]:
    """Contagens calculadas localmente a partir da classificação gravada."""
    linhas = session.execute(
        select(ClassificacaoDoComentario.categoria, func.count()).group_by(
            ClassificacaoDoComentario.categoria
        )
    ).all()
    return {categoria: int(total) for categoria, total in linhas}


def criar_handler_analisar_comentarios(
    engine: Engine,
    cliente_de: Callable[[], LLMClient],
    agora: Callable[[], datetime] = _agora_utc,
    semanal: bool = False,
) -> Handler:
    def analisar(ctx: JobContext) -> None:
        with _UMA_ANALISE_POR_VEZ:
            _analisar(ctx)

    def _analisar(ctx: JobContext) -> None:
        momento = agora()
        with Session(engine) as session:
            if semanal and not analise_semanal_ligada(session):
                ctx.set_result({"motivo": "análise semanal desligada"})
                return
            pendentes = session.scalars(
                select(Comentario)
                .outerjoin(
                    ClassificacaoDoComentario,
                    ClassificacaoDoComentario.comentario_id == Comentario.id,
                )
                .where(ClassificacaoDoComentario.id.is_(None))
                .order_by(Comentario.id)
            ).all()
            ids = [c.id for c in pendentes]
            textos = [c.texto for c in pendentes]
            refazer_temas = temas_pendentes(session)
        if not textos and not refazer_temas:
            ctx.set_result({"classificados": 0, "temas": 0, "contagem": _contagem()})
            return

        cliente = cliente_de()
        classificados = 0
        try:
            for inicio in range(0, len(textos), TAMANHO_DO_LOTE):
                lote = textos[inicio : inicio + TAMANHO_DO_LOTE]
                sistema, usuario = prompt_de_classificacao(lote)
                mapa = interpreta_classificacao(cliente.complete(sistema, usuario), len(lote))
                with Session(engine) as session:
                    for n, categoria in mapa.items():
                        session.add(
                            ClassificacaoDoComentario(
                                comentario_id=ids[inicio + n - 1],
                                categoria=categoria,
                                analisado_em=momento,
                            )
                        )
                    session.commit()
                classificados += len(mapa)

            with Session(engine) as session:
                pedidos = session.scalars(
                    select(Comentario)
                    .join(
                        ClassificacaoDoComentario,
                        ClassificacaoDoComentario.comentario_id == Comentario.id,
                    )
                    .where(ClassificacaoDoComentario.categoria == CATEGORIA_DE_TEMA)
                    .order_by(Comentario.id)
                ).all()
                textos_pedidos = [c.texto for c in pedidos]
            temas_salvos = 0
            if textos_pedidos:
                sistema, usuario = prompt_de_temas(textos_pedidos)
                temas = interpreta_temas(cliente.complete(sistema, usuario), len(textos_pedidos))
                with Session(engine) as session:
                    session.execute(delete(TemaSugerido))  # a análise do canal substitui a anterior
                    for nome, numeros in temas:
                        session.add(
                            TemaSugerido(
                                tema=nome[:200],
                                mencoes=len(numeros),  # contagem local, não do LLM
                                exemplos=[
                                    textos_pedidos[n - 1] for n in numeros[:EXEMPLOS_POR_TEMA]
                                ],
                                analisado_em=momento,
                            )
                        )
                    session.merge(
                        Setting(key=SETTING_TEMAS_ANALISADOS_EM, value=momento.isoformat())
                    )
                    session.commit()
                temas_salvos = len(temas)
        except InvalidLLMOutputError as erro:
            raise TemporaryJobError(f"resposta de análise inválida: {erro}") from erro
        ctx.set_result(
            {"classificados": classificados, "temas": temas_salvos, "contagem": _contagem()}
        )

    def _contagem() -> dict[str, Any]:
        with Session(engine) as session:
            return dict(contagem_por_categoria(session))

    return analisar

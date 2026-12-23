"""Etapas de edição ligadas por padrão e por vídeo (RF-22, F4-T06).

Ordem fixa: corte de silêncios → reenquadramento 9:16 → legendas. Quadros e capa (RF-20) rodam
depois dos metadados e leem o vídeo final desta cadeia. Cada etapa tem uma chave no padrão das
Configurações e pode ser trocada para um vídeo específico na tela Revisão (`items.etapas`).

Este módulo decide, para cada etapa, se ela está ativa e qual arquivo ela lê e grava. Os
handlers usam estas funções, para que a regra não fique espalhada.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from sqlalchemy import Connection, Engine, select
from sqlalchemy.orm import Session

from youchannel_engine import settings_store
from youchannel_engine.db.models import Derivative, Item, Transcript
from youchannel_engine.jobs.errors import TemporaryJobError

_log = logging.getLogger(__name__)

ETAPA_CORTE = "corte"
ETAPA_REENQUADRAMENTO = "reenquadramento"
ETAPA_LEGENDAS = "legendas"
ETAPA_QUADROS = "quadros"

# Ordem da cadeia de edição; quadros e capa ficam de fora porque rodam depois dos metadados.
ORDEM_DA_EDICAO: tuple[str, ...] = (ETAPA_CORTE, ETAPA_REENQUADRAMENTO, ETAPA_LEGENDAS)
ETAPAS: tuple[str, ...] = (*ORDEM_DA_EDICAO, ETAPA_QUADROS)

CHAVE_DA_ETAPA: dict[str, str] = {
    ETAPA_CORTE: "silence_cut_enabled",
    ETAPA_REENQUADRAMENTO: "reframe_enabled",
    ETAPA_LEGENDAS: "captions_enabled",
    ETAPA_QUADROS: "thumbnails_enabled",
}
DERIVADO_DA_ETAPA: dict[str, str] = {
    ETAPA_CORTE: "corte",
    ETAPA_REENQUADRAMENTO: "reenquadrado",
    ETAPA_LEGENDAS: "legendado",
}


def etapa_ativa(engine: Engine, item_id: int, etapa: str) -> bool:
    """Liga/desliga da etapa para o vídeo: a escolha dele, se houver; senão, o padrão."""
    if etapa not in ETAPAS:
        raise ValueError(f"etapa desconhecida: {etapa!r}")
    with Session(engine) as session:
        item = session.get(Item, item_id)
        escolha = (item.etapas or {}).get(etapa) if item is not None else None
    if isinstance(escolha, bool):
        return escolha
    return settings_store.valor(engine, CHAVE_DA_ETAPA[etapa]) == "true"


def etapas_do_item(engine: Engine, item_id: int) -> dict[str, dict[str, bool]]:
    """Estado de cada etapa para a Revisão: se está ativa e se a escolha é deste vídeo."""
    with Session(engine) as session:
        item = session.get(Item, item_id)
        if item is None:
            raise LookupError(f"item {item_id} não existe")
        escolhas = dict(item.etapas or {})
    return {
        etapa: {
            "ativa": etapa_ativa(engine, item_id, etapa),
            "personalizada": isinstance(escolhas.get(etapa), bool),
        }
        for etapa in ETAPAS
    }


def salva_etapas_do_item(
    engine: Engine | Connection, item_id: int, mudancas: Mapping[str, Any]
) -> None:
    """Grava a escolha de etapas do vídeo. `None` volta a etapa ao padrão das Configurações.

    Com uma `Connection` já em transação, quem a abriu é quem confirma (R10-17).
    """
    for etapa, valor in mudancas.items():
        if etapa not in ETAPAS:
            raise ValueError(f"etapa desconhecida: {etapa!r}")
        if valor is not None and not isinstance(valor, bool):
            raise ValueError(f"escolha da etapa {etapa!r} precisa ser verdadeiro, falso ou nulo")
    with Session(engine) as session:
        item = session.get(Item, item_id)
        if item is None:
            raise LookupError(f"item {item_id} não existe")
        atuais = dict(item.etapas or {})
        for etapa, valor in mudancas.items():
            if valor is None:
                atuais.pop(etapa, None)
            else:
                atuais[etapa] = valor
        item.etapas = atuais or None
        session.commit()


def preparar_pasta(pasta: Path) -> None:
    """Cria a pasta dos derivados; indisponível (ex.: disco removido), o job tenta de novo.

    `PermissionError` sobe como está: quem o trata é `arquivo_em_uso_e_temporario`.
    """
    try:
        pasta.mkdir(parents=True, exist_ok=True)
    except PermissionError:
        raise
    except OSError as erro:
        raise TemporaryJobError(f"pasta de trabalho indisponível: {erro}") from erro


def _em_pasta_de_derivados(pai: Path, pasta: Path) -> bool:
    """`pai` é `pasta` ou a equivalente dela sob outra pasta de trabalho (RF-22).

    `pasta` é `.../derivados` ou uma subpasta do item, como `.../derivados/thumbnails-1`.
    """
    if pai == pasta:
        return True
    if pasta.name == settings_store.DERIVADOS_DIRNAME:
        return pai.name == settings_store.DERIVADOS_DIRNAME
    return (pai.parent.name, pai.name) == (settings_store.DERIVADOS_DIRNAME, pasta.name)


def mesmo_arquivo(caminho: Path, outro: Path) -> bool:
    """Se os caminhos levam ao mesmo arquivo ou pasta, ainda que o texto difira (link, `..`)."""
    try:
        return os.path.samefile(caminho, outro)
    except OSError:  # um deles não existe: compara os caminhos resolvidos
        return caminho.resolve() == outro.resolve()


def e_video_bruto(session: Session, caminho: Path) -> bool:
    """Se o arquivo é o vídeo bruto de algum item: nunca é apagado como derivado (RN-05)."""
    brutos = session.scalars(select(Item.source_path))
    return any(mesmo_arquivo(Path(bruto), caminho) for bruto in brutos)


def recusar_sobrescrever_bruto(engine: Engine, item_id: int, destino: Path) -> None:
    """Falha definitiva se a saída da etapa for o próprio vídeo bruto do item (RN-05)."""
    with Session(engine) as session:
        item = session.get(Item, item_id)
        if item is None:
            raise LookupError(f"item {item_id} não existe")
        # Os brutos de todos os itens contam: um derivado antigo importado como outro item
        # não pode ser sobrescrito pela etapa de um item diferente (RN-05, R2-B3).
        brutos = [Path(caminho) for caminho in session.scalars(select(Item.source_path))]
    for bruto in brutos:
        if mesmo_arquivo(bruto, destino):
            raise ValueError(
                f"a etapa gravaria por cima do vídeo original ({bruto}); "
                "mova ou renomeie o arquivo e importe de novo"
            )


def remove_derivados(
    session: Session,
    derivados: Iterable[Derivative],
    pasta_derivados: Path,
    preservar: Path | None = None,
) -> None:
    """Apaga os arquivos e as linhas dos derivados; fora da pasta deles, só a linha sai.

    Arquivo que é o vídeo bruto de algum item fica; só a linha sai (RN-05).
    Com a pasta do arquivo indisponível, a linha fica (RF-21).
    A linha só sai depois do arquivo: se ele estiver aberto em outro programa (Windows), ela
    fica, o resto segue e o erro sobe ao final para o job tentar de novo (R18-12).
    """
    pasta = pasta_derivados.resolve()
    falha: OSError | None = None
    for derivado in derivados:
        caminho = Path(derivado.path)
        if (
            caminho != preservar
            and _em_pasta_de_derivados(caminho.resolve().parent, pasta)
            and not e_video_bruto(session, caminho)
        ):
            try:
                # Sem a pasta (disco ou rede offline), a ausência não prova que o arquivo saiu.
                if not caminho.parent.is_dir():
                    _log.warning("edit: folder unavailable, keeping %s", caminho)
                    continue
                caminho.unlink(missing_ok=True)
            except OSError as erro:
                falha = erro
                continue
        session.delete(derivado)
    session.commit()
    if falha is not None:
        raise falha


def derivado_mais_recente(session: Session, item_id: int, kind: str) -> Derivative | None:
    return session.scalars(
        select(Derivative)
        .where(Derivative.item_id == item_id, Derivative.kind == kind)
        .order_by(Derivative.id.desc())
    ).first()


def video_de_entrada(engine: Engine, item_id: int, etapa: str) -> Path:
    """Arquivo que a etapa lê: o resultado da etapa anterior ativa, ou o bruto (RN-05)."""
    with Session(engine) as session:
        item = session.get(Item, item_id)
        if item is None:
            raise LookupError(f"item {item_id} não existe")
        origem = Path(item.source_path)
        anteriores = (
            ORDEM_DA_EDICAO[: ORDEM_DA_EDICAO.index(etapa)] if etapa in ORDEM_DA_EDICAO else ()
        )
        for anterior in reversed(anteriores):
            if not etapa_ativa(engine, item_id, anterior):
                continue
            derivado = derivado_mais_recente(session, item_id, DERIVADO_DA_ETAPA[anterior])
            if derivado is not None:
                return Path(derivado.path)
        return origem


def derivado_final(engine: Engine, item_id: int) -> Derivative | None:
    """Derivado que a publicação envia: a última etapa de edição ativa e pronta; None é o bruto."""
    with Session(engine) as session:
        for etapa in reversed(ORDEM_DA_EDICAO):
            if not etapa_ativa(engine, item_id, etapa):
                continue
            derivado = derivado_mais_recente(session, item_id, DERIVADO_DA_ETAPA[etapa])
            if derivado is not None:
                session.expunge(derivado)
                return derivado
    return None


def segmentos_da_edicao(engine: Engine, item_id: int) -> list[dict[str, Any]]:
    """Trechos com tempo no vídeo que as legendas leem: remapeados se o corte estiver ativo."""
    with Session(engine) as session:
        if etapa_ativa(engine, item_id, ETAPA_CORTE):
            corte = derivado_mais_recente(session, item_id, DERIVADO_DA_ETAPA[ETAPA_CORTE])
            if corte is not None and corte.params and "segments" in corte.params:
                return list(corte.params["segments"])
        transcricao = session.scalars(
            select(Transcript).where(Transcript.item_id == item_id)
        ).first()
        return list(transcricao.segments) if transcricao is not None else []


def video_final(engine: Engine, item_id: int) -> Path:
    """Vídeo final da cadeia de edição, ou o bruto se nenhuma etapa gerou arquivo."""
    derivado = derivado_final(engine, item_id)
    if derivado is not None:
        return Path(derivado.path)
    with Session(engine) as session:
        item = session.get(Item, item_id)
        if item is None:
            raise LookupError(f"item {item_id} não existe")
        return Path(item.source_path)

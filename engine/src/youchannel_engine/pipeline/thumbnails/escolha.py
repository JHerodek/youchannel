"""Listagem e escolha dos quadros e da capa na tela Revisão (RF-20, F4-T04b).

A escolha é uma marca `escolhida` no `params` do derivado (sem migração). Só uma imagem por item
fica marcada: escolher outra limpa a anterior. Imagens vão ao renderer como data URL em base64, o
que não exige protocolo novo no processo main.
"""

from __future__ import annotations

import base64
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from youchannel_engine.db.models import Derivative, Item
from youchannel_engine.pipeline.thumbnails.handler import DERIVADO_CAPA, DERIVADO_QUADRO

ROTULOS = {DERIVADO_QUADRO: "quadro", DERIVADO_CAPA: "capa"}


@dataclass(frozen=True, slots=True)
class Miniatura:
    id: int
    kind: str
    tempo_s: float | None
    escolhida: bool
    data_url: str


def _data_url(caminho: Path) -> str:
    dados = base64.b64encode(caminho.read_bytes()).decode("ascii")
    return f"data:image/jpeg;base64,{dados}"


def _tem_arquivo(caminho: Path) -> bool:
    return caminho.is_file() and caminho.stat().st_size > 0


def _derivados_de_imagem(session: Session, item_id: int) -> list[Derivative]:
    return list(
        session.scalars(
            select(Derivative)
            .where(
                Derivative.item_id == item_id,
                Derivative.kind.in_([DERIVADO_QUADRO, DERIVADO_CAPA]),
            )
            .order_by(Derivative.id)
        ).all()
    )


def lista_miniaturas(session: Session, item_id: int) -> list[Miniatura]:
    if session.get(Item, item_id) is None:
        raise LookupError(f"item {item_id} não existe")
    miniaturas: list[Miniatura] = []
    for derivado in _derivados_de_imagem(session, item_id):
        if not _tem_arquivo(Path(derivado.path)):
            continue  # arquivo perdido ou nunca gravado (R13-07)
        params = derivado.params or {}
        tempo = params.get("tempo_s")
        miniaturas.append(
            Miniatura(
                id=derivado.id,
                kind=ROTULOS[derivado.kind],
                tempo_s=float(tempo) if tempo is not None else None,
                escolhida=bool(params.get("escolhida", False)),
                data_url=_data_url(Path(derivado.path)),
            )
        )
    return miniaturas


def imagem_escolhida(session: Session, item_id: int) -> Path | None:
    """Arquivo da miniatura marcada pelo usuário; None sem escolha ou com o arquivo perdido."""
    for derivado in _derivados_de_imagem(session, item_id):
        if (derivado.params or {}).get("escolhida") and _tem_arquivo(Path(derivado.path)):
            return Path(derivado.path)
    return None


def escolhe_miniatura(session: Session, item_id: int, derivado_id: int) -> None:
    """Marca `derivado_id` como escolhido e desmarca os outros do item."""
    alvo = session.get(Derivative, derivado_id)
    if (
        alvo is None
        or alvo.item_id != item_id
        or alvo.kind not in ROTULOS
        or not _tem_arquivo(Path(alvo.path))
    ):
        raise LookupError(f"miniatura {derivado_id} não existe neste item")
    for derivado in _derivados_de_imagem(session, item_id):
        params = dict(derivado.params or {})
        marcado = derivado.id == derivado_id
        if bool(params.get("escolhida", False)) != marcado:
            # Nova dict: o SQLAlchemy só detecta a mudança em JSON se o valor for trocado.
            derivado.params = {**params, "escolhida": marcado}
    session.commit()

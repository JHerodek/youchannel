"""Publicador e derivado falsos do modo de teste (`YOUCHANNEL_FAKE_PIPELINE=1`).

Sem rede e sem conta real: só existem para o e2e de publicação com a janela fechada
(F2-4-T06b). Nunca são registrados fora do modo de teste (RN-01: o vídeo não sai da máquina).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from youchannel_engine.db.models import Account, Derivative, Item, Publication
from youchannel_engine.publishers.base import (
    EstadoPublicacao,
    PedidoPublicacao,
    ResultadoEnvio,
    Retomada,
)


class PublicadorFalso:
    """Aceita o envio e devolve um ID de publicação; não fala com nenhuma rede."""

    network = "youtube"

    def upload(
        self,
        token: str,
        pedido: PedidoPublicacao,
        arquivo: Path,
        retomada: Retomada | None = None,
    ) -> ResultadoEnvio:
        return ResultadoEnvio(external_id=f"falso-{arquivo.stem}")

    def schedule(
        self,
        token: str,
        pedido: PedidoPublicacao,
        arquivo: Path,
        publicar_em: datetime,
        retomada: Retomada | None = None,
    ) -> ResultadoEnvio:
        return self.upload(token, pedido, arquivo, retomada)

    def status(self, token: str, external_id: str) -> EstadoPublicacao:
        raise NotImplementedError("o modo de teste não consulta o estado na rede")


def preparar_derivado_de_teste(engine: Engine, item_id: int) -> None:
    """Dá às publicações do item um derivado: o próprio vídeo bruto (só no modo de teste).

    A edição que gera o derivado de verdade é da F4; até lá o modo de teste publica o original.
    """
    with Session(engine) as session:
        item = session.get(Item, item_id)
        if item is None:
            return
        derivado = Derivative(item_id=item_id, kind="teste", path=item.source_path, params=None)
        session.add(derivado)
        session.flush()
        pendentes = session.scalars(
            select(Publication).where(
                Publication.item_id == item_id, Publication.derivative_id.is_(None)
            )
        ).all()
        for publicacao in pendentes:
            publicacao.derivative_id = derivado.id
            publicacao.updated_at = datetime.now(UTC)
        session.commit()


def semear_publicacao_de_teste(engine: Engine, agora: datetime) -> None:
    """Cria uma publicação agendada para 3 dias depois, se o banco não tiver nenhuma.

    Só no modo de teste (F3-3-T03, e2e do Calendário): sem criação real de publicação até as
    aprovações entrarem. A data distante impede o agendador de disparar durante o teste.
    """
    with Session(engine) as session:
        if session.scalar(select(Publication.id).limit(1)) is not None:
            return
        item = Item(
            source_path="teste-agendado.mp4",
            file_hash="teste-agendado",
            state="importado",
            created_at=agora,
        )
        conta = Account(
            network="youtube",
            display_name="Conta da semente do calendário",
            external_id="semente-do-calendario",
            state="conectada",
        )
        session.add_all([item, conta])
        session.flush()
        session.add(
            Publication(
                item_id=item.id,
                account_id=conta.id,
                network="youtube",
                state="agendado",
                scheduled_for=agora + timedelta(days=3),
                created_at=agora,
                updated_at=agora,
            )
        )
        session.commit()

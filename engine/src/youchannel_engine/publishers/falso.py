"""Publicador e derivado falsos do modo de teste (`YOUCHANNEL_FAKE_PIPELINE=1`).

Sem rede e sem conta real: só existem para o e2e de publicação com a janela fechada
(F2-4-T06b). Nunca são registrados fora do modo de teste (RN-01: o vídeo não sai da máquina).
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from youchannel_engine.db.models import (
    Account,
    CrosspostRule,
    Derivative,
    Item,
    Publication,
    PublicationAttempt,
)
from youchannel_engine.publishers.base import (
    EstadoPublicacao,
    PedidoPublicacao,
    ResultadoEnvio,
    Retomada,
)
from youchannel_engine.publishers.youtube import MetricasDoVideo


class PublicadorFalso:
    """Aceita o envio e devolve um ID de publicação; não fala com nenhuma rede."""

    def __init__(self, rede: str = "youtube") -> None:
        self.network = rede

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


VALORES_DE_METRICA_DE_TESTE = {
    "views": 1234.0,
    "likes": 56.0,
    "comments": 7.0,
    "shares": 3.0,
    "averageViewDuration": 42.0,
    "averageViewPercentage": 37.5,
    "estimatedMinutesWatched": 900.0,
    "subscribersGained": 2.0,
}


class ColetorFalsoDeMetricas:
    """Coletor de métricas do modo de teste: valores fixos, sem rede (RF-26)."""

    def metricas(
        self,
        token: str,
        video_id: str,
        inicio: date,
        fim: date,
        coletado_em: datetime | None = None,
    ) -> MetricasDoVideo:
        agora = coletado_em or datetime.now(UTC)
        return MetricasDoVideo(
            video_id,
            inicio.isoformat(),
            fim.isoformat(),
            agora.isoformat(),
            dict(VALORES_DE_METRICA_DE_TESTE),
        )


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


SEMENTE_EXTERNAL_ID = "semente-do-calendario"
SEMENTE_CONTA = "Conta da semente do calendário"
SEMENTE_ERRO = "Cota diária da rede excedida. Nova tentativa amanhã."


def semear_publicacao_de_teste(engine: Engine, agora: datetime) -> None:
    """Garante uma publicação de teste, com uma tentativa de exemplo (F3-3-T03 e T04).

    Só no modo de teste. Idempotente: reutiliza a conta da semente e não cria outra
    publicação nem outra tentativa. Agendada para 3 dias depois, para o agendador não
    disparar durante o teste.
    """
    with Session(engine) as session:
        conta = session.scalar(select(Account).where(Account.external_id == SEMENTE_EXTERNAL_ID))
        if conta is None:
            item = Item(
                source_path="teste-agendado.mp4",
                file_hash="teste-agendado",
                state="importado",
                created_at=agora,
            )
            conta = Account(
                network="youtube",
                display_name=SEMENTE_CONTA,
                external_id=SEMENTE_EXTERNAL_ID,
                state="conectada",
            )
            session.add_all([item, conta])
            session.flush()
            publicacao: Publication | None = None
        else:
            publicacao = session.scalar(
                select(Publication).where(Publication.account_id == conta.id).limit(1)
            )
        if publicacao is None:
            item_id = session.scalar(select(Item.id).where(Item.file_hash == "teste-agendado"))
            publicacao = Publication(
                item_id=item_id,
                account_id=conta.id,
                network="youtube",
                state="agendado",
                scheduled_for=agora + timedelta(days=3),
                created_at=agora,
                updated_at=agora,
            )
            session.add(publicacao)
            session.flush()
        tem_tentativa = session.scalar(
            select(PublicationAttempt.id)
            .where(PublicationAttempt.publication_id == publicacao.id)
            .limit(1)
        )
        if tem_tentativa is None:
            session.add(
                PublicationAttempt(
                    publication_id=publicacao.id,
                    started_at=agora,
                    finished_at=agora,
                    result="aguardando_quota",
                    error_code="quota",
                    error_message=SEMENTE_ERRO,
                )
            )
        session.commit()


REGRA_DE_TESTE = "teste-tres-redes"
REDES_DE_TESTE = ["youtube", "instagram", "tiktok"]
INTERVALO_DE_TESTE_MIN = 120


def semear_regra_de_teste(engine: Engine) -> None:
    """Regra de cross-posting para o e2e (F3-3-T07): três redes com 2 h entre elas. Idempotente.

    A tela grava a regra pela API (RF-12); aqui o e2e a semeia direto, sem passar pela tela.
    """
    with Session(engine) as session:
        existe = session.scalar(
            select(CrosspostRule.id).where(CrosspostRule.name == REGRA_DE_TESTE)
        )
        if existe is not None:
            return
        session.add(
            CrosspostRule(
                name=REGRA_DE_TESTE,
                networks=list(REDES_DE_TESTE),
                interval_minutes=INTERVALO_DE_TESTE_MIN,
            )
        )
        session.commit()


def semear_picos_de_teste(engine: Engine) -> None:
    """Picos de teste para o e2e: todas as horas, então o próximo pico é a próxima hora cheia.

    O modo automático agenda no próximo pico (RF-11); com a tabela padrão o horário poderia cair
    dias adiante, fora do tempo dos e2e. Só no modo de teste.
    """
    from youchannel_engine.scheduler.peaks import Janela, gravar_janelas

    todas = [Janela(dia=dia, inicio=0, fim=24) for dia in range(7)]
    for rede in REDES_DE_TESTE:
        gravar_janelas(engine, rede, todas)

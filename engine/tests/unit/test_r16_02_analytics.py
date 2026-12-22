"""R16-02 (RF-26, RF-28): métricas recusadas por falta de permissão não ficam silenciosas.

Banco SQLite real e adaptador real do YouTube com transporte falso; nenhuma chamada à rede.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from youchannel_engine.db.models import Account, Base, Item, MetricaDaPublicacao, Publication
from youchannel_engine.db.session import create_sqlite_engine
from youchannel_engine.jobs.metricas import (
    KIND_COLETAR_METRICAS,
    criar_handler_coletar_metricas,
    enfileira_coleta,
)
from youchannel_engine.jobs.queue import JobQueue
from youchannel_engine.jobs.worker import JobContext
from youchannel_engine.publishers.youtube import PublisherRejectedError, Resposta, YouTubePublisher

AGORA = datetime(2026, 12, 16, 9, 0, tzinfo=UTC)
MENSAGEM = "conta sem permissão de métricas: reconecte o YouTube"


def _recusa(motivo: str) -> Resposta:
    corpo = {"error": {"code": 403, "errors": [{"reason": motivo}]}}
    return 403, {}, json.dumps(corpo).encode()


SEM_PERMISSAO = _recusa("insufficientPermissions")
ACEITA: Resposta = (
    200,
    {},
    json.dumps({"columnHeaders": [{"name": "views"}], "rows": [[3]]}).encode(),
)


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    motor = create_sqlite_engine(tmp_path / "banco.sqlite")
    Base.metadata.create_all(motor)
    yield motor
    motor.dispose()


def _publicacao(engine: Engine, tmp_path: Path, video: str) -> None:
    with Session(engine) as session:
        item = Item(
            source_path=str(tmp_path / f"{video}.mp4"),
            file_hash=video.ljust(64, "0"),
            state="pronto",
            warnings=[],
            created_at=AGORA,
        )
        conta = Account(
            network="youtube",
            display_name="Conta de teste",
            external_id=f"ext-{video}",
            state="conectada",
            created_at=AGORA,
        )
        session.add_all([item, conta])
        session.flush()
        session.add(
            Publication(
                item_id=item.id,
                account_id=conta.id,
                network="youtube",
                state="publicado",
                external_id=video,
                created_at=AGORA,
                updated_at=AGORA,
            )
        )
        session.commit()


def _coleta(engine: Engine, respostas: dict[str, Resposta]) -> None:
    def transporte(
        metodo: str, url: str, cabecalhos: dict[str, str], corpo: bytes, timeout: float
    ) -> Resposta:
        return next(resposta for video, resposta in respostas.items() if video in url)

    fila = JobQueue(engine)
    ctx = JobContext(
        job_id=enfileira_coleta(fila, AGORA),
        item_id=None,
        kind=KIND_COLETAR_METRICAS,
        attempts=1,
        payload=None,
        _queue=fila,
    )
    criar_handler_coletar_metricas(
        engine, YouTubePublisher(transporte), lambda _conta: "token", agora=lambda: AGORA
    )(ctx)


def _linhas(engine: Engine) -> int:
    with Session(engine) as session:
        return len(session.scalars(select(MetricaDaPublicacao)).all())


def test_r16_02_todas_sem_permissao_falha_o_job_com_mensagem(
    engine: Engine, tmp_path: Path
) -> None:
    _publicacao(engine, tmp_path, "vid00000001")
    _publicacao(engine, tmp_path, "vid00000002")

    with pytest.raises(PublisherRejectedError, match=MENSAGEM):
        _coleta(engine, {"vid00000001": SEM_PERMISSAO, "vid00000002": SEM_PERMISSAO})


def test_r16_02_recusa_parcial_nao_falha_o_job(engine: Engine, tmp_path: Path) -> None:
    _publicacao(engine, tmp_path, "vid00000001")
    _publicacao(engine, tmp_path, "vid00000002")

    _coleta(engine, {"vid00000001": SEM_PERMISSAO, "vid00000002": ACEITA})

    assert _linhas(engine) == 1


def test_r16_02_recusa_por_outro_motivo_nao_manda_reconectar(
    engine: Engine, tmp_path: Path
) -> None:
    _publicacao(engine, tmp_path, "vid00000001")

    _coleta(engine, {"vid00000001": _recusa("forbidden")})

    assert _linhas(engine) == 0

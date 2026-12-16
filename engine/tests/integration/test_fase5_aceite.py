"""Aceite da fase 5 (F5-T08): a cadeia de métricas roda do pedido até o painel.

Sem rede: o coletor é o de modo de teste (`fake_pipeline`), e as rotas e o worker são os
de produção. O CI e o `release.yml` (sem publicar) cobrem o restante da fase.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import Account, Item, ItemMetadata, Publication
from youchannel_engine.jobs.queue import JobQueue
from youchannel_engine.jobs.worker import Worker
from youchannel_engine.main import create_app, handlers_do_pipeline
from youchannel_engine.publishers.falso import VALORES_DE_METRICA_DE_TESTE

TOKEN = "token-de-teste-da-sessao"
AGORA = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)


@pytest.fixture
def app(tmp_path: Path) -> Iterator[FastAPI]:
    migrate_database(tmp_path / "dados")
    aplicacao = create_app(
        Settings(
            port=8765,
            session_token=TOKEN,
            data_dir=tmp_path / "dados",
            fake_pipeline=True,
        )
    )
    yield aplicacao
    aplicacao.state.engine.dispose()


def _publicacao_do_youtube(engine: Engine) -> int:
    """Uma publicação do YouTube já publicada, com ID do vídeo, como após um envio real."""
    with Session(engine) as session:
        item = Item(
            source_path="aceite.mp4",
            file_hash="aceite".ljust(64, "0"),
            state="pronto",
            warnings=[],
            created_at=AGORA,
        )
        session.add(item)
        session.flush()
        conta = Account(
            network="youtube",
            display_name="Canal de aceite",
            external_id="ext-aceite",
            state="conectada",
            created_at=AGORA,
        )
        session.add(conta)
        session.flush()
        meta = ItemMetadata(
            item_id=item.id,
            network="youtube",
            title="Vídeo do aceite",
            description="d",
            hashtags=[],
            tags=[],
            adjusted=False,
            created_at=AGORA,
        )
        session.add(meta)
        session.flush()
        publicacao = Publication(
            item_id=item.id,
            account_id=conta.id,
            network="youtube",
            state="publicado",
            external_id="vidAceite01",
            metadata_id=meta.id,
            created_at=AGORA,
            updated_at=AGORA,
        )
        session.add(publicacao)
        session.commit()
        return publicacao.id


def test_fase5_pedido_coleta_worker_e_painel(app: FastAPI) -> None:
    engine = app.state.engine
    publicacao_id = _publicacao_do_youtube(engine)
    cliente = TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"})

    # 1. O painel começa sem coleta.
    assert cliente.get("/api/v1/metricas").json()["itens"] == []

    # 2. O pedido da tela enfileira o job, e o worker o executa com o coletor de teste.
    pedido = cliente.post("/api/v1/metricas/coleta")
    assert pedido.status_code == 202
    fila = JobQueue(engine)
    tipos = handlers_do_pipeline(app.state.settings, engine, fila)
    worker = Worker(fila, tipos)
    while worker.process_next():
        pass

    # 3. O painel mostra a coleta gravada para a publicação.
    itens = cliente.get("/api/v1/metricas").json()["itens"]
    assert [item["publicacao_id"] for item in itens] == [publicacao_id]
    assert itens[0]["video_id"] == "vidAceite01"
    assert itens[0]["valores"] == VALORES_DE_METRICA_DE_TESTE

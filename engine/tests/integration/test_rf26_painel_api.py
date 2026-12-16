"""Rotas de métricas (RF-26): lista da última coleta por publicação e pedido de coleta."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import (
    Account,
    Item,
    ItemMetadata,
    Job,
    MetricaDaPublicacao,
    Publication,
)
from youchannel_engine.main import create_app

TOKEN = "token-de-teste-da-sessao"
ANTIGA = datetime(2026, 12, 15, 9, 0, tzinfo=UTC)
NOVA = datetime(2026, 12, 16, 9, 0, tzinfo=UTC)


@pytest.fixture
def app(tmp_path: Path) -> Iterator[FastAPI]:
    migrate_database(tmp_path / "dados")
    aplicacao = create_app(Settings(port=8765, session_token=TOKEN, data_dir=tmp_path / "dados"))
    yield aplicacao
    aplicacao.state.engine.dispose()


def _publicacao(
    engine: Engine,
    nome: str,
    estado: str = "publicado",
    rede: str = "youtube",
    video: str | None = "vid00000001",
    titulo: str | None = None,
) -> int:
    with Session(engine) as session:
        item = Item(
            source_path=f"{nome}.mp4",
            file_hash=nome.ljust(64, "0"),
            state="pronto",
            warnings=[],
            created_at=ANTIGA,
        )
        session.add(item)
        session.flush()
        conta = Account(
            network=rede,
            display_name="Conta",
            external_id=f"ext-{nome}",
            state="conectada",
            created_at=ANTIGA,
        )
        session.add(conta)
        session.flush()
        meta = None
        if titulo is not None:
            meta = ItemMetadata(
                item_id=item.id,
                network="youtube",
                title=titulo,
                description="d",
                hashtags=[],
                tags=[],
                adjusted=False,
                created_at=ANTIGA,
            )
            session.add(meta)
            session.flush()
        publicacao = Publication(
            item_id=item.id,
            account_id=conta.id,
            network=rede,
            state=estado,
            external_id=video,
            metadata_id=meta.id if meta else None,
            created_at=ANTIGA,
            updated_at=ANTIGA,
        )
        session.add(publicacao)
        session.commit()
        return publicacao.id


def _metrica(engine, publicacao_id: int, coletado: datetime, views: float) -> None:  # type: ignore[no-untyped-def]
    with Session(engine) as session:
        session.add(
            MetricaDaPublicacao(
                publication_id=publicacao_id,
                inicio=date(2026, 11, 16),
                fim=date(2026, 12, 15),
                coletado_em=coletado,
                valores={"views": views},
            )
        )
        session.commit()


def test_rf26_lista_so_a_coleta_mais_recente_de_cada_publicacao(app: FastAPI) -> None:
    engine = app.state.engine
    publicacao = _publicacao(engine, "a", titulo="Vídeo A")
    _metrica(engine, publicacao, ANTIGA, 10.0)
    _metrica(engine, publicacao, NOVA, 99.0)

    resposta = TestClient(app).get("/api/v1/metricas", headers={"Authorization": f"Bearer {TOKEN}"})

    assert resposta.status_code == 200
    corpo = resposta.json()
    assert len(corpo["itens"]) == 1
    assert corpo["itens"][0]["valores"] == {"views": 99.0}
    assert corpo["itens"][0]["titulo"] == "Vídeo A"
    assert corpo["itens"][0]["video_id"] == "vid00000001"
    assert corpo["ultima_coleta"].startswith("2026-12-16T09:00:00")


def test_rf26_ignora_publicacao_que_nao_e_do_youtube_ou_sem_video(app: FastAPI) -> None:
    engine = app.state.engine
    tiktok = _publicacao(engine, "t", rede="tiktok", video="tt1")
    _metrica(engine, tiktok, NOVA, 1.0)
    sem_video = _publicacao(engine, "s", video=None)
    _metrica(engine, sem_video, NOVA, 2.0)

    corpo = (
        TestClient(app).get("/api/v1/metricas", headers={"Authorization": f"Bearer {TOKEN}"}).json()
    )

    assert corpo == {"ultima_coleta": None, "itens": []}


def test_rf26_pedido_de_coleta_enfileira_o_job(app: FastAPI) -> None:
    resposta = TestClient(app).post(
        "/api/v1/metricas/coleta", headers={"Authorization": f"Bearer {TOKEN}"}
    )

    assert resposta.status_code == 202
    job_id = resposta.json()["job_id"]
    with Session(app.state.engine) as session:
        job = session.scalar(select(Job).where(Job.id == job_id))
    assert job is not None
    assert job.kind == "coletar_metricas"
    assert job.item_id is None

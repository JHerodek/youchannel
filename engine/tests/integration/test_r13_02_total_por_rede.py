"""R13-02 (RF-26): a lista de métricas traz o total por rede, além de cada publicação."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import Account, Item, MetricaDaPublicacao, Publication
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


def _canal(engine: Engine) -> int:
    with Session(engine) as session:
        conta = Account(
            network="youtube",
            display_name="Canal",
            external_id="ext-canal",
            state="conectada",
            created_at=ANTIGA,
        )
        session.add(conta)
        session.commit()
        return conta.id


def _publicacao_com_coletas(
    engine: Engine, conta_id: int, nome: str, *coletas: tuple[datetime, dict[str, float]]
) -> None:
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
        publicacao = Publication(
            item_id=item.id,
            account_id=conta_id,
            network="youtube",
            state="publicado",
            external_id=f"vid-{nome}",
            created_at=ANTIGA,
            updated_at=ANTIGA,
        )
        session.add(publicacao)
        session.flush()
        for coletado_em, valores in coletas:
            session.add(
                MetricaDaPublicacao(
                    publication_id=publicacao.id,
                    inicio=date(2026, 11, 16),
                    fim=date(2026, 12, 15),
                    coletado_em=coletado_em,
                    valores=valores,
                )
            )
        session.commit()


def _listar(app: FastAPI) -> dict[str, object]:
    resposta = TestClient(app).get("/api/v1/metricas", headers={"Authorization": f"Bearer {TOKEN}"})
    assert resposta.status_code == 200
    corpo: dict[str, object] = resposta.json()
    return corpo


def test_r13_02_soma_visualizacoes_e_engajamento_por_rede(app: FastAPI) -> None:
    engine = app.state.engine
    canal = _canal(engine)
    _publicacao_com_coletas(
        engine,
        canal,
        "a",
        (ANTIGA, {"views": 999.0, "likes": 999.0}),
        (NOVA, {"views": 120.0, "likes": 9.0, "comments": 2.0, "shares": 1.0, "dislikes": 7.0}),
    )
    _publicacao_com_coletas(engine, canal, "b", (NOVA, {"views": 30.0, "likes": 3.0}))

    assert _listar(app)["totais"] == [
        {"rede": "youtube", "visualizacoes": 150.0, "engajamento": 15.0}
    ]


def test_r13_02_publicacao_sem_dados_soma_zero(app: FastAPI) -> None:
    engine = app.state.engine
    canal = _canal(engine)
    _publicacao_com_coletas(engine, canal, "a", (NOVA, {"views": 30.0, "likes": 3.0}))
    _publicacao_com_coletas(engine, canal, "b", (NOVA, {}))

    assert _listar(app)["totais"] == [
        {"rede": "youtube", "visualizacoes": 30.0, "engajamento": 3.0}
    ]


def test_r13_02_rede_sem_nenhum_dado_nao_inventa_numero(app: FastAPI) -> None:
    engine = app.state.engine
    _publicacao_com_coletas(engine, _canal(engine), "a", (NOVA, {}))

    assert _listar(app)["totais"] == [
        {"rede": "youtube", "visualizacoes": None, "engajamento": None}
    ]

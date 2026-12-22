"""R12-12: agendar as redes que faltam não duplica por conta, e a sugestão olha só quem falta."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import Account, Item, ItemMetadata, Publication
from youchannel_engine.main import create_app
from youchannel_engine.scheduler import peaks

TOKEN = "token-de-teste-da-sessao"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
FUSO = "America/Sao_Paulo"


@pytest.fixture
def app(tmp_path: Path) -> Iterator[FastAPI]:
    migrate_database(tmp_path / "dados")
    aplicacao = create_app(Settings(port=8765, session_token=TOKEN, data_dir=tmp_path / "dados"))
    yield aplicacao
    aplicacao.state.engine.dispose()


def _conta(app: FastAPI, nome: str) -> int:
    with Session(app.state.engine) as session:
        conta = Account(network="youtube", display_name=nome, external_id=nome, state="conectada")
        session.add(conta)
        session.commit()
        return conta.id


def _item(app: FastAPI) -> int:
    with Session(app.state.engine) as session:
        indice = session.query(Item).count()
        item = Item(
            source_path=f"{indice}.mp4",
            file_hash=str(indice),
            state="aprovado",
            created_at=datetime.now(UTC),
        )
        session.add(item)
        session.flush()
        session.add(
            ItemMetadata(
                item_id=item.id,
                network="youtube",
                title="Título",
                description="Descrição",
                hashtags=[],
                tags=[],
                adjusted=False,
                created_at=datetime.now(UTC),
            )
        )
        session.commit()
        return item.id


def _publicacao(app: FastAPI, item: int, conta: int, estado: str, horario: datetime) -> None:
    with Session(app.state.engine) as session:
        session.add(
            Publication(
                item_id=item,
                account_id=conta,
                network="youtube",
                state=estado,
                scheduled_for=horario,
                created_at=datetime.now(UTC),
                updated_at=datetime.now(UTC),
            )
        )
        session.commit()


def _agenda_faltantes(app: FastAPI, item: int) -> list[tuple[int, str]]:
    resposta = TestClient(app).post(
        f"/api/v1/videos/{item}/agendar-redes-faltantes",
        json={"scheduled_for": (datetime.now(UTC) + timedelta(hours=1)).isoformat()},
        headers=AUTH,
    )
    assert resposta.status_code == 200
    with Session(app.state.engine) as session:
        publicacoes = session.scalars(
            select(Publication).where(Publication.item_id == item).order_by(Publication.id)
        ).all()
        return [(p.account_id, p.state) for p in publicacoes]


@pytest.mark.parametrize("estado", ["agendado", "publicado", "falhou"])
def test_r12_12_conta_com_publicacao_ativa_nao_recebe_outra(app: FastAPI, estado: str) -> None:
    primeira, segunda = _conta(app, "a"), _conta(app, "b")
    item = _item(app)
    _publicacao(app, item, primeira, estado, datetime.now(UTC) + timedelta(days=1))

    assert _agenda_faltantes(app, item) == [(primeira, estado), (segunda, "agendado")]


def test_r12_12_conta_com_publicacao_cancelada_recebe_nova(app: FastAPI) -> None:
    primeira, segunda = _conta(app, "a"), _conta(app, "b")
    item = _item(app)
    _publicacao(app, item, primeira, "agendado", datetime.now(UTC) + timedelta(days=1))
    _publicacao(app, item, segunda, "cancelado", datetime.now(UTC) + timedelta(days=1))

    assert _agenda_faltantes(app, item) == [
        (primeira, "agendado"),
        (segunda, "cancelado"),
        (segunda, "agendado"),
    ]


def _sugestao(app: FastAPI, item: int) -> datetime:
    resposta = TestClient(app).get(
        "/api/v1/peaks/youtube/proximo", params={"item_id": item}, headers=AUTH
    )
    assert resposta.status_code == 200
    momento = datetime.fromisoformat(resposta.json()["momento_utc"])
    return momento.replace(tzinfo=UTC) if momento.tzinfo is None else momento.astimezone(UTC)


def _pico(app: FastAPI) -> datetime:
    pico = peaks.proximo_pico(app.state.engine, "youtube", datetime.now(UTC), FUSO)
    assert pico is not None
    return pico


def test_r12_12_sugestao_ignora_ocupacao_de_conta_que_nao_vai_receber(app: FastAPI) -> None:
    primeira, _ = _conta(app, "a"), _conta(app, "b")
    item = _item(app)
    pico = _pico(app)
    _publicacao(app, item, primeira, "agendado", pico + timedelta(days=1))
    _publicacao(app, _item(app), primeira, "agendado", pico)

    assert _sugestao(app, item) == pico


def test_r12_12_sugestao_pula_ocupacao_da_conta_que_falta(app: FastAPI) -> None:
    primeira, segunda = _conta(app, "a"), _conta(app, "b")
    item = _item(app)
    pico = _pico(app)
    _publicacao(app, item, primeira, "agendado", pico + timedelta(days=1))
    _publicacao(app, _item(app), segunda, "agendado", pico)

    assert _sugestao(app, item) > pico

"""R12-11: a sugestão escolhe como o modo automático e ignora as publicações do próprio item."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import Account, CrosspostRule, Item, Publication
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


def _pico(app: FastAPI, rede: str, desde: datetime) -> datetime:
    pico = peaks.proximo_pico(app.state.engine, rede, desde, FUSO)
    assert pico is not None
    return pico


def _media(app: FastAPI) -> datetime:
    agora = datetime.now(UTC)
    youtube = _pico(app, "youtube", agora)
    return youtube + (_pico(app, "instagram", agora) - youtube) / 2


def _regra_com_duas_redes(app: FastAPI) -> int:
    with Session(app.state.engine) as session:
        contas = [
            Account(network=r, display_name=r, external_id=f"id-{r}", state="conectada")
            for r in ("youtube", "instagram")
        ]
        session.add_all(contas)
        session.add(
            CrosspostRule(name="duas", networks=["youtube", "instagram"], interval_minutes=0)
        )
        session.commit()
        return contas[0].id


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
        session.commit()
        return item.id


def _ocupa(app: FastAPI, item: int, conta: int, horario: datetime) -> None:
    with Session(app.state.engine) as session:
        session.add(
            Publication(
                item_id=item,
                account_id=conta,
                network="youtube",
                state="agendado",
                scheduled_for=horario,
                created_at=datetime.now(UTC),
                updated_at=datetime.now(UTC),
            )
        )
        session.commit()


def _sugestao(app: FastAPI, item: int | None = None) -> datetime:
    resposta = TestClient(app).get(
        "/api/v1/peaks/youtube/proximo",
        params={} if item is None else {"item_id": item},
        headers=AUTH,
    )
    assert resposta.status_code == 200
    momento = datetime.fromisoformat(resposta.json()["momento_utc"])
    return momento.replace(tzinfo=UTC) if momento.tzinfo is None else momento.astimezone(UTC)


def test_r12_11_sugestao_com_a_media_livre_devolve_a_media(app: FastAPI) -> None:
    _regra_com_duas_redes(app)

    assert _sugestao(app) == _media(app)


def test_r12_11_sugestao_com_a_media_ocupada_usa_a_primeira_rede(app: FastAPI) -> None:
    youtube = _regra_com_duas_redes(app)
    media = _media(app)
    _ocupa(app, _item(app), youtube, media)

    assert _sugestao(app) == _pico(app, "youtube", media)


def test_r12_11_sugestao_ignora_a_publicacao_do_proprio_item(app: FastAPI) -> None:
    youtube = _regra_com_duas_redes(app)
    media = _media(app)
    item = _item(app)
    _ocupa(app, item, youtube, media)

    assert _sugestao(app, item) == media


def test_r12_11_sugestao_pula_a_publicacao_de_outro_item(app: FastAPI) -> None:
    youtube = _regra_com_duas_redes(app)
    media = _media(app)
    _ocupa(app, _item(app), youtube, media)

    assert _sugestao(app, _item(app)) == _pico(app, "youtube", media)


def test_r12_11_sugestao_de_item_inexistente_responde_404(app: FastAPI) -> None:
    resposta = TestClient(app).get(
        "/api/v1/peaks/youtube/proximo", params={"item_id": 999}, headers=AUTH
    )

    assert resposta.status_code == 404

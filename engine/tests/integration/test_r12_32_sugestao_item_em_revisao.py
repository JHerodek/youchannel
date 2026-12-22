"""R12-32: item devolvido à Revisão não conta como destino a conta que já recebeu o vídeo."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import (
    Account,
    CrosspostRule,
    Item,
    ItemMetadata,
    Publication,
)
from youchannel_engine.main import create_app
from youchannel_engine.scheduler import peaks

TOKEN = "token-de-teste-da-sessao"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
FUSO = "America/Sao_Paulo"
REDES = ("youtube", "tiktok")


@pytest.fixture
def app(tmp_path: Path) -> Iterator[FastAPI]:
    migrate_database(tmp_path / "dados")
    aplicacao = create_app(Settings(port=8765, session_token=TOKEN, data_dir=tmp_path / "dados"))
    yield aplicacao
    aplicacao.state.engine.dispose()


def _item(session: Session, estado: str) -> int:
    indice = session.query(Item).count()
    item = Item(
        source_path=f"{indice}.mp4",
        file_hash=str(indice),
        state=estado,
        created_at=datetime.now(UTC),
    )
    session.add(item)
    session.flush()
    session.add_all(
        ItemMetadata(
            item_id=item.id,
            network=rede,
            title="Título",
            description="Descrição",
            hashtags=[],
            tags=[],
            adjusted=False,
            created_at=datetime.now(UTC),
        )
        for rede in REDES
    )
    return item.id


def _publicacao(session: Session, item: int, conta: int, estado: str, horario: datetime) -> None:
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


def test_r12_32_item_em_revisao_so_olha_as_contas_que_faltam(app: FastAPI) -> None:
    agora = datetime.now(UTC)
    youtube = peaks.proximo_pico(app.state.engine, "youtube", agora, FUSO)
    tiktok = peaks.proximo_pico(app.state.engine, "tiktok", agora, FUSO)
    assert youtube is not None and tiktok is not None
    media = youtube + (tiktok - youtube) / 2
    with Session(app.state.engine) as session:
        contas = [
            Account(network=r, display_name=r, external_id=f"id-{r}", state="conectada")
            for r in REDES
        ]
        session.add_all(contas)
        session.add(CrosspostRule(name="duas", networks=list(REDES), interval_minutes=0))
        session.flush()
        item = _item(session, "transcrito")
        _publicacao(session, item, contas[0].id, "publicado", agora - timedelta(days=1))
        _publicacao(session, _item(session, "aprovado"), contas[0].id, "agendado", media)
        session.commit()

    resposta = TestClient(app).get(
        "/api/v1/peaks/youtube/proximo", params={"item_id": item}, headers=AUTH
    )

    assert resposta.status_code == 200
    momento = datetime.fromisoformat(resposta.json()["momento_utc"])
    if momento.tzinfo is None:
        momento = momento.replace(tzinfo=UTC)
    assert momento == media

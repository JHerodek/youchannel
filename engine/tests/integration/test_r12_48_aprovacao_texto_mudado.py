"""R12-48: a aprovação recusa o texto que mudou desde a tela (RN-03, RF-05)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import (
    Account,
    CrosspostRule,
    Item,
    ItemMetadata,
    Publication,
    Transcript,
)
from youchannel_engine.main import create_app

TOKEN = "token-de-teste-da-sessao"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
T0 = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)
REDES = ["youtube", "instagram"]


@pytest.fixture
def app(tmp_path: Path) -> Iterator[FastAPI]:
    migrate_database(tmp_path / "dados")
    aplicacao = create_app(Settings(port=8765, session_token=TOKEN, data_dir=tmp_path / "dados"))
    yield aplicacao
    aplicacao.state.engine.dispose()


@pytest.fixture
def client(app: FastAPI) -> TestClient:
    return TestClient(app)


@pytest.fixture
def video(app: FastAPI) -> int:
    with Session(app.state.engine) as session:
        for rede in REDES:
            session.add(
                Account(
                    network=rede,
                    display_name=rede,
                    external_id=rede,
                    state="conectada",
                    created_at=T0,
                )
            )
        session.add(CrosspostRule(name="duas", networks=REDES, interval_minutes=0))
        item = Item(source_path="/v/a.mp4", file_hash="h", state="transcrito", created_at=T0)
        session.add(item)
        session.flush()
        session.add(
            Transcript(item_id=item.id, language="pt", text="texto", segments=[], created_at=T0)
        )
        for rede in REDES:
            session.add(
                ItemMetadata(
                    item_id=item.id,
                    network=rede,
                    title=f"A {rede}",
                    description="Descrição A",
                    hashtags=["#a"],
                    tags=["a"],
                    adjusted=False,
                    created_at=T0,
                )
            )
        session.commit()
        return item.id


def _impressoes(client: TestClient, video: int) -> dict[str, str]:
    corpo = client.get(f"/api/v1/videos/{video}/revisao", headers=AUTH).json()
    return {linha["network"]: linha.get("fingerprint", "") for linha in corpo["metadata"]}


def _aprovar(client: TestClient, video: int, impressoes: dict[str, str] | None) -> tuple[int, str]:
    corpo: dict[str, object] = {
        "scheduled_for": (datetime.now(UTC) + timedelta(hours=1)).isoformat()
    }
    if impressoes is not None:
        corpo["text_fingerprints"] = impressoes
    resposta = client.post(f"/api/v1/videos/{video}/aprovar", json=corpo, headers=AUTH)
    return resposta.status_code, str(resposta.json().get("detail", ""))


def _troca(app: FastAPI, rede: str, campo: str, valor: object) -> None:
    """Como o job `metadados` repetido: grava outro texto por baixo da tela."""
    with Session(app.state.engine) as session:
        linha = session.scalars(select(ItemMetadata).where(ItemMetadata.network == rede)).one()
        setattr(linha, campo, valor)
        session.commit()


def _estado(app: FastAPI, video: int) -> tuple[str, int]:
    with Session(app.state.engine) as session:
        item = session.get(Item, video)
        assert item is not None
        total = session.scalar(select(func.count()).select_from(Publication))
        return item.state, total or 0


@pytest.mark.parametrize(
    ("campo", "valor"),
    [("title", "B"), ("description", "B"), ("hashtags", ["#b"]), ("tags", ["b"])],
)
def test_r12_48_texto_mudado_desde_a_tela_responde_409_sem_agendar(
    client: TestClient, app: FastAPI, video: int, campo: str, valor: object
) -> None:
    vistas = _impressoes(client, video)
    _troca(app, "instagram", campo, valor)

    status, detalhe = _aprovar(client, video, vistas)

    assert status == 409
    assert "instagram" in detalhe
    assert _estado(app, video) == ("transcrito", 0)


def test_r12_48_rede_sem_impressao_na_aprovacao_responde_409(
    client: TestClient, app: FastAPI, video: int
) -> None:
    vistas = _impressoes(client, video)
    del vistas["instagram"]

    assert _aprovar(client, video, vistas)[0] == 409
    assert _estado(app, video) == ("transcrito", 0)


def test_r12_48_texto_igual_ao_da_tela_e_agendado(
    client: TestClient, app: FastAPI, video: int
) -> None:
    assert _aprovar(client, video, _impressoes(client, video))[0] == 200
    assert _estado(app, video) == ("aprovado", 2)


def test_r12_48_releitura_apos_409_permite_aprovar_o_texto_novo(
    client: TestClient, app: FastAPI, video: int
) -> None:
    antigas = _impressoes(client, video)
    _troca(app, "youtube", "title", "B")
    assert _aprovar(client, video, antigas)[0] == 409

    assert _aprovar(client, video, _impressoes(client, video))[0] == 200
    assert _estado(app, video) == ("aprovado", 2)


def test_r12_48_cliente_antigo_sem_o_campo_continua_aprovando(
    client: TestClient, app: FastAPI, video: int
) -> None:
    _troca(app, "youtube", "title", "B")

    assert _aprovar(client, video, None)[0] == 200
    assert _estado(app, video) == ("aprovado", 2)

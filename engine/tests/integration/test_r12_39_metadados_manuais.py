"""R12-39: com o LLM em falha, os metadados podem ser escritos à mão na Revisão (FL-01)."""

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
from youchannel_engine.db.models import Account, CrosspostRule, Item, ItemMetadata, Publication
from youchannel_engine.main import create_app

REDES = ["youtube", "instagram"]


@pytest.fixture
def app(tmp_path: Path) -> Iterator[FastAPI]:
    migrate_database(tmp_path)
    aplicacao = create_app(Settings(port=8765, session_token="t" * 32, data_dir=tmp_path))
    yield aplicacao
    aplicacao.state.engine.dispose()


@pytest.fixture
def client(app: FastAPI) -> TestClient:
    return TestClient(app, headers={"Authorization": f"Bearer {'t' * 32}"})


@pytest.fixture
def video(app: FastAPI) -> int:
    """Item transcrito sem metadados, como fica quando o job `metadados` falha."""
    agora = datetime.now(UTC)
    with Session(app.state.engine) as session:
        for rede in REDES:
            session.add(
                Account(
                    network=rede,
                    display_name=rede,
                    external_id=rede,
                    state="conectada",
                    created_at=agora,
                )
            )
        session.add(CrosspostRule(name="duas", networks=REDES, interval_minutes=0))
        item = Item(source_path="/v/a.mp4", file_hash="h", state="transcrito", created_at=agora)
        session.add(item)
        session.commit()
        return item.id


def _corpo(titulo: str = "Escrito à mão") -> dict[str, object]:
    return {"title": titulo, "description": "D", "hashtags": ["#a"], "tags": ["aula"]}


def _horario() -> str:
    return (datetime.now(UTC) + timedelta(days=1)).isoformat()


def _linhas(app: FastAPI) -> list[tuple[str, str]]:
    with Session(app.state.engine) as session:
        return [(m.network, m.title) for m in session.scalars(select(ItemMetadata))]


def test_r12_39_put_cria_a_linha_de_metadados_da_rede(
    client: TestClient, app: FastAPI, video: int
) -> None:
    resposta = client.put(f"/api/v1/videos/{video}/metadados/youtube", json=_corpo())

    assert resposta.status_code == 200, resposta.text
    assert _linhas(app) == [("youtube", "Escrito à mão")]
    assert [m["network"] for m in resposta.json()["metadata"]] == ["youtube"]


def test_r12_39_revisao_informa_as_redes_sem_metadados_com_os_limites(
    client: TestClient, video: int
) -> None:
    antes = client.get(f"/api/v1/videos/{video}/revisao").json()["networks_without_metadata"]
    assert [r["network"] for r in antes] == REDES
    assert antes[0]["limits"]["title_max"] == 100

    client.put(f"/api/v1/videos/{video}/metadados/youtube", json=_corpo())
    depois = client.get(f"/api/v1/videos/{video}/revisao").json()["networks_without_metadata"]
    assert [r["network"] for r in depois] == ["instagram"]


def test_r12_39_aprovar_depois_de_escrever_a_mao_agenda(
    client: TestClient, app: FastAPI, video: int
) -> None:
    for rede in REDES:
        client.put(f"/api/v1/videos/{video}/metadados/{rede}", json=_corpo(rede))

    resposta = client.post(f"/api/v1/videos/{video}/aprovar", json={"scheduled_for": _horario()})

    assert resposta.status_code == 200, resposta.text
    assert resposta.json()["item"]["state"] == "aprovado"
    assert resposta.json()["networks_without_metadata"] == []
    with Session(app.state.engine) as session:
        redes = [p.network for p in session.scalars(select(Publication))]
    assert sorted(redes) == sorted(REDES)


def test_r12_39_sem_metadado_escrito_aprovar_continua_409(client: TestClient, video: int) -> None:
    resposta = client.post(f"/api/v1/videos/{video}/aprovar", json={"scheduled_for": _horario()})

    assert resposta.status_code == 409


def test_r12_39_rede_fora_da_regra_continua_404(
    client: TestClient, app: FastAPI, video: int
) -> None:
    resposta = client.put(f"/api/v1/videos/{video}/metadados/tiktok", json=_corpo())

    assert resposta.status_code == 404
    assert _linhas(app) == []


def test_r12_39_escrita_manual_respeita_o_limite_da_rede(
    client: TestClient, app: FastAPI, video: int
) -> None:
    resposta = client.put(f"/api/v1/videos/{video}/metadados/youtube", json=_corpo("x" * 101))

    assert resposta.status_code == 422
    assert _linhas(app) == []

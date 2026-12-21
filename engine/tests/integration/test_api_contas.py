"""Contas conectadas (RF-07): só a conta vai ao motor; o token fica no cofre do main (RN-08)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.main import create_app

TOKEN = "token-de-teste-da-sessao"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


@pytest.fixture
def app(tmp_path: Path) -> Iterator[FastAPI]:
    migrate_database(tmp_path / "dados")
    aplicacao = create_app(Settings(port=8765, session_token=TOKEN, data_dir=tmp_path / "dados"))
    yield aplicacao
    aplicacao.state.engine.dispose()


def test_rf07_conectar_listar_e_desconectar_youtube(app: FastAPI) -> None:
    cliente = TestClient(app)
    criada = cliente.post(
        "/api/v1/accounts",
        json={"network": "youtube", "display_name": "Canal", "external_id": "UC123"},
        headers=AUTH,
    )
    assert criada.status_code == 201
    conta_id = criada.json()["id"]
    assert criada.json()["state"] == "conectada"

    lista = cliente.get("/api/v1/accounts", headers=AUTH).json()["items"]
    assert [c["external_id"] for c in lista] == ["UC123"]
    assert "token" not in criada.text

    assert cliente.delete(f"/api/v1/accounts/{conta_id}", headers=AUTH).status_code == 204
    apos = cliente.get("/api/v1/accounts", headers=AUTH).json()["items"]
    assert apos[0]["state"] == "desconectada"


def test_rf07_reconectar_a_mesma_conta_nao_duplica(app: FastAPI) -> None:
    cliente = TestClient(app)
    corpo = {"network": "youtube", "display_name": "Canal", "external_id": "UC123"}
    primeira = cliente.post("/api/v1/accounts", json=corpo, headers=AUTH).json()["id"]
    segunda = cliente.post("/api/v1/accounts", json=corpo, headers=AUTH).json()["id"]
    assert primeira == segunda


def test_rf07_rede_sem_adaptador_e_recusada(app: FastAPI) -> None:
    resposta = TestClient(app).post(
        "/api/v1/accounts",
        json={"network": "kwai", "display_name": "x", "external_id": "1"},
        headers=AUTH,
    )
    assert resposta.status_code == 422


def test_rf07_conta_instagram_conecta_e_reconecta_sem_duplicar(app: FastAPI) -> None:
    cliente = TestClient(app)
    corpo = {"network": "instagram", "display_name": "@canal", "external_id": "17841400000"}
    criada = cliente.post("/api/v1/accounts", json=corpo, headers=AUTH)
    assert criada.status_code == 201
    assert criada.json()["network"] == "instagram"
    assert criada.json()["state"] == "conectada"
    segunda = cliente.post("/api/v1/accounts", json=corpo, headers=AUTH).json()["id"]
    assert segunda == criada.json()["id"]


def test_rf07_conta_tiktok_conecta_com_open_id_e_reconecta_sem_duplicar(app: FastAPI) -> None:
    cliente = TestClient(app)
    corpo = {"network": "tiktok", "display_name": "Conta TikTok", "external_id": "open-id-teste"}
    criada = cliente.post("/api/v1/accounts", json=corpo, headers=AUTH)
    assert criada.status_code == 201
    assert criada.json()["network"] == "tiktok"
    assert criada.json()["state"] == "conectada"
    segunda = cliente.post("/api/v1/accounts", json=corpo, headers=AUTH).json()["id"]
    assert segunda == criada.json()["id"]


def test_fc4_t05_desconectar_descarta_o_token_e_pede_acao_nas_publicacoes(app: FastAPI) -> None:
    """R4-A4 (D4-1): desconectar apaga o token da memória e move as publicações pendentes."""
    from datetime import UTC, datetime, timedelta

    from sqlalchemy.orm import Session

    from youchannel_engine.db.models import Item, Job, Publication
    from youchannel_engine.jobs.errors import TemporaryJobError

    cliente = TestClient(app)
    conta_id = cliente.post(
        "/api/v1/accounts",
        json={"network": "youtube", "display_name": "Canal", "external_id": "UC1"},
        headers=AUTH,
    ).json()["id"]
    expira = (datetime.now(UTC) + timedelta(hours=1)).isoformat()
    cliente.put(
        f"/api/v1/accounts/{conta_id}/token",
        json={"access_token": "segredo", "expira_em": expira},
        headers=AUTH,
    )
    assert app.state.segredos.token_de(conta_id) == "segredo"

    agora = datetime.now(UTC)
    with Session(app.state.engine) as session:
        item = Item(source_path="a.mp4", file_hash="h", state="importado", created_at=agora)
        session.add(item)
        session.flush()
        ids = {}
        for estado in ("agendado", "enfileirada", "aguardando_quota", "atrasado", "publicado"):
            pub = Publication(
                item_id=item.id,
                account_id=conta_id,
                network="youtube",
                state=estado,
                scheduled_for=agora + timedelta(days=1),
                created_at=agora,
                updated_at=agora,
            )
            session.add(pub)
            session.flush()
            ids[estado] = pub.id
        session.add(
            Job(
                item_id=item.id,
                kind="publicar",
                state="na_fila",
                payload={"publication_id": ids["enfileirada"]},
                created_at=agora,
                updated_at=agora,
            )
        )
        session.commit()

    assert cliente.delete(f"/api/v1/accounts/{conta_id}", headers=AUTH).status_code == 204

    with pytest.raises(TemporaryJobError):
        app.state.segredos.token_de(conta_id)
    with Session(app.state.engine) as session:
        estados = {k: session.get(Publication, v).state for k, v in ids.items()}  # type: ignore[union-attr]
        job = session.query(Job).filter(Job.kind == "publicar").one()
        assert job.state == "cancelado"
    assert estados == {
        "agendado": "requer_acao",
        "enfileirada": "requer_acao",
        "aguardando_quota": "requer_acao",
        "atrasado": "requer_acao",
        "publicado": "publicado",
    }


def test_r5_b5_token_revogado_marca_a_conta_e_pede_acao_nas_publicacoes(app: FastAPI) -> None:
    """R5-B5: renovação definitivamente falha no main: conta `requer_acao` e publicações idem."""
    from datetime import UTC, datetime, timedelta

    from sqlalchemy.orm import Session

    from youchannel_engine.db.models import Item, Publication

    cliente = TestClient(app)
    conta_id = cliente.post(
        "/api/v1/accounts",
        json={"network": "youtube", "display_name": "Canal", "external_id": "UC1"},
        headers=AUTH,
    ).json()["id"]
    agora = datetime.now(UTC)
    with Session(app.state.engine) as session:
        item = Item(source_path="a.mp4", file_hash="h", state="importado", created_at=agora)
        session.add(item)
        session.flush()
        pub = Publication(
            item_id=item.id,
            account_id=conta_id,
            network="youtube",
            state="enfileirada",
            scheduled_for=agora + timedelta(days=1),
            created_at=agora,
            updated_at=agora,
        )
        session.add(pub)
        session.commit()
        pub_id = pub.id

    resposta = cliente.post(f"/api/v1/accounts/{conta_id}/requires-action", headers=AUTH)
    assert resposta.status_code == 204

    conta = cliente.get("/api/v1/accounts", headers=AUTH).json()["items"][0]
    assert conta["state"] == "requer_acao"
    with Session(app.state.engine) as session:
        assert session.get(Publication, pub_id).state == "requer_acao"  # type: ignore[union-attr]
    assert cliente.post("/api/v1/accounts/999/requires-action", headers=AUTH).status_code == 404


def test_r6_4_listagem_devolve_conta_requer_acao_e_reconectar_a_reativa(app: FastAPI) -> None:
    """R6-4: a listagem traz a conta `requer_acao`; reconectar volta a `conectada`."""
    cliente = TestClient(app)
    corpo = {"network": "youtube", "display_name": "Canal", "external_id": "UC1"}
    conta_id = cliente.post("/api/v1/accounts", json=corpo, headers=AUTH).json()["id"]
    cliente.post(f"/api/v1/accounts/{conta_id}/requires-action", headers=AUTH)

    contas = cliente.get("/api/v1/accounts", headers=AUTH).json()["items"]
    assert [(c["id"], c["state"]) for c in contas] == [(conta_id, "requer_acao")]

    nova = cliente.post("/api/v1/accounts", json=corpo, headers=AUTH).json()
    assert (nova["id"], nova["state"]) == (conta_id, "conectada")

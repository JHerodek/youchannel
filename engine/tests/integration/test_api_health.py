from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from youchannel_engine import __version__
from youchannel_engine.core.config import Settings
from youchannel_engine.main import create_app

TOKEN = "token-de-teste-da-sessao"


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app(Settings(port=8765, session_token=TOKEN)))


def test_rp06_health_ok(client: TestClient) -> None:
    response = client.get("/api/v1/health", headers={"Authorization": f"Bearer {TOKEN}"})

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": __version__}
    assert response.headers["content-type"].startswith("application/json")


def test_rnf06_sem_token_401(client: TestClient) -> None:
    response = client.get("/api/v1/health")

    assert response.status_code == 401
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.headers["www-authenticate"] == "Bearer"
    body = response.json()
    assert body["status"] == 401
    assert body["title"] == "Unauthorized"
    assert body["type"] == "about:blank"
    assert body["instance"] == "/api/v1/health"


def test_rnf06_token_errado_401(client: TestClient) -> None:
    response = client.get("/api/v1/health", headers={"Authorization": "Bearer outro-token"})

    assert response.status_code == 401


def test_rnf06_esquema_diferente_de_bearer_401(client: TestClient) -> None:
    response = client.get("/api/v1/health", headers={"Authorization": f"Basic {TOKEN}"})

    assert response.status_code == 401


def test_rp06_erro_404_no_formato_rfc9457(client: TestClient) -> None:
    response = client.get("/api/v1/nao-existe", headers={"Authorization": f"Bearer {TOKEN}"})

    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["instance"] == "/api/v1/nao-existe"

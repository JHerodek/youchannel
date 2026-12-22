"""R17-05: chave do LLM por provedor, "json" no teste da OpenAI e resposta com markdown."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from youchannel_engine import settings_store
from youchannel_engine.comments.analysis.analise import interpreta_classificacao
from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.jobs.errors import TemporaryJobError
from youchannel_engine.main import _cliente_do_llm, create_app
from youchannel_engine.pipeline.metadata.generate import interpreta_resposta
from youchannel_engine.pipeline.metadata.types import InvalidLLMOutputError

TOKEN = "token-de-teste-da-sessao"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
METADADOS = {"title": "T {x}", "description": "D", "hashtags": ["#a"], "tags": ["a"]}


@pytest.fixture
def app(tmp_path: Path) -> FastAPI:
    migrate_database(tmp_path)
    return create_app(Settings(port=8765, session_token=TOKEN, data_dir=tmp_path))


def _chave_enviada(app: FastAPI) -> str:
    cliente = _cliente_do_llm(app.state.engine, app.state.segredos)()
    return str(cliente.api_key)  # type: ignore[attr-defined]


def _definir(cliente: TestClient, chave: str, provedor: str) -> None:
    corpo = {"api_key": chave, "provider": provedor}
    assert cliente.put("/api/v1/settings/llm-key", json=corpo, headers=AUTH).status_code == 204


def test_r17_05_troca_de_provedor_nao_usa_a_chave_do_anterior(app: FastAPI) -> None:
    cliente = TestClient(app)
    _definir(cliente, "chave-anthropic", "anthropic")
    settings_store.gravar(app.state.engine, {"llm_provider": "openai", "llm_model": "m"})
    with pytest.raises(TemporaryJobError, match="não configurada"):
        _chave_enviada(app)
    _definir(cliente, "chave-openai", "openai")
    assert _chave_enviada(app) == "chave-openai"
    settings_store.gravar(app.state.engine, {"llm_provider": "anthropic"})
    assert _chave_enviada(app) == "chave-anthropic"


def test_r17_05_chave_de_outro_provedor_nao_substitui_a_do_configurado(app: FastAPI) -> None:
    cliente = TestClient(app)
    _definir(cliente, "chave-anthropic", "anthropic")
    _definir(cliente, "chave-openai", "openai")
    assert _chave_enviada(app) == "chave-anthropic"


def test_r17_05_provedor_desconhecido_e_recusado(app: FastAPI) -> None:
    cliente = TestClient(app)
    corpo = {"api_key": "x", "provider": "outro"}
    assert cliente.put("/api/v1/settings/llm-key", json=corpo, headers=AUTH).status_code == 422


def test_r17_05_teste_da_openai_cita_json_nas_mensagens(app: FastAPI) -> None:
    corpos: list[dict[str, object]] = []

    def post_falso(
        url: str, headers: dict[str, str], corpo: bytes, timeout: float
    ) -> tuple[int, dict[str, str], bytes]:
        corpos.append(json.loads(corpo))
        return 200, {}, b'{"choices": [{"message": {"content": "{}"}}]}'

    app.state.llm_post = post_falso
    resposta = TestClient(app).post(
        "/api/v1/settings/llm-key/teste",
        json={"api_key": "k", "provider": "openai", "model": "m"},
        headers=AUTH,
    )
    assert resposta.status_code == 200
    assert "json" in json.dumps(corpos[0]["messages"]).lower()


@pytest.mark.parametrize(
    "molde", ["```json\n{}\n```", "```\n{}\n```", "Segue o JSON:\n```json\n{}\n```\nPronto."]
)
def test_r17_05_json_entre_crases_e_aceito(molde: str) -> None:
    metadados = interpreta_resposta(molde.replace("{}", json.dumps(METADADOS)))
    assert metadados.title == "T {x}"
    classificacao = json.dumps({"classificacoes": [{"n": 1, "categoria": "outro"}]})
    assert interpreta_classificacao(molde.replace("{}", classificacao), 1) == {1: "outro"}


@pytest.mark.parametrize("bruta", ["sem objeto", '```json\n{"title": \n```', "[1, 2]"])
def test_r17_05_resposta_invalida_continua_falhando(bruta: str) -> None:
    with pytest.raises(InvalidLLMOutputError):
        interpreta_resposta(bruta)
    with pytest.raises(InvalidLLMOutputError):
        interpreta_classificacao(bruta, 1)

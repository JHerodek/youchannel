"""Configurações (RF-22), chave do LLM só em memória (RN-08) e download com consentimento."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import Job, Setting
from youchannel_engine.main import create_app

TOKEN = "token-de-teste-da-sessao"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


def _app(data_dir: Path, handlers: dict[str, Any] | None = None) -> FastAPI:
    return create_app(
        Settings(port=8765, session_token=TOKEN, data_dir=data_dir), handlers=handlers
    )


@pytest.fixture
def dados(tmp_path: Path) -> Path:
    pasta = tmp_path / "dados"
    migrate_database(pasta)
    return pasta


@pytest.fixture
def app(dados: Path) -> Iterator[FastAPI]:
    aplicacao = _app(dados)
    yield aplicacao
    aplicacao.state.engine.dispose()


def _cliente(app: FastAPI) -> TestClient:
    return TestClient(app)


def test_rf22_config_persiste_depois_de_reiniciar(app: FastAPI, dados: Path) -> None:
    cliente = _cliente(app)
    resposta = cliente.put(
        "/api/v1/settings",
        json={
            "timezone": "Europe/Lisbon",
            "transcription_model": "base",
            "review_mode": "automatico",
        },
        headers=AUTH,
    )
    assert resposta.status_code == 200
    antes = cliente.get("/api/v1/settings", headers=AUTH).json()["values"]
    app.state.engine.dispose()

    # Reinício: outra instância do motor sobre o mesmo diretório de dados.
    segunda = _app(dados)
    try:
        depois = TestClient(segunda).get("/api/v1/settings", headers=AUTH).json()["values"]
    finally:
        segunda.state.engine.dispose()
    assert depois == antes
    assert depois["timezone"] == "Europe/Lisbon"
    assert depois["transcription_model"] == "base"
    assert depois["review_mode"] == "automatico"


@pytest.mark.parametrize(
    ("campo", "valor"),
    [
        ("timezone", "Marte/Olympus"),
        ("transcription_model", "gigante"),
        ("review_mode", "sempre"),
        ("llm_provider", "outro"),
    ],
)
def test_rf22_valor_invalido_e_recusado_sem_gravar(app: FastAPI, campo: str, valor: str) -> None:
    cliente = _cliente(app)
    resposta = cliente.put("/api/v1/settings", json={campo: valor}, headers=AUTH)
    assert resposta.status_code == 422
    with Session(app.state.engine) as session:
        assert session.get(Setting, campo) is None


def test_rf22_campo_fora_da_lista_e_recusado(app: FastAPI) -> None:
    # O motor não grava o que não implementa.
    resposta = _cliente(app).put(
        "/api/v1/settings", json={"peak_hours_enabled": True}, headers=AUTH
    )
    assert resposta.status_code == 422


def test_rn08_chave_do_llm_nao_vai_ao_banco(app: FastAPI, dados: Path) -> None:
    cliente = _cliente(app)
    chave = "sk-ant-segredo-de-teste-123"
    assert (
        cliente.put("/api/v1/settings/llm-key", json={"api_key": chave}, headers=AUTH).status_code
        == 204
    )
    assert app.state.segredos.llm() == chave
    with Session(app.state.engine) as session:
        valores = [linha.value for linha in session.scalars(select(Setting)).all()]
    assert chave not in valores
    assert all(chave not in (linha or "") for linha in valores)
    assert chave not in repr(app.state.segredos)


def test_teste_da_chave_chama_o_provedor_uma_vez_e_nao_grava(app: FastAPI) -> None:
    chamadas: list[tuple[str, str]] = []

    def post_falso(
        url: str, headers: dict[str, str], corpo: bytes, timeout: float
    ) -> tuple[int, dict[str, str], bytes]:
        chamadas.append((url, headers.get("x-api-key", "")))
        return 200, {}, b'{"content": [{"type": "text", "text": "ok"}]}'

    app.state.llm_post = post_falso
    cliente = _cliente(app)
    resposta = cliente.post(
        "/api/v1/settings/llm-key/teste",
        json={"api_key": "chave-de-teste", "provider": "anthropic"},
        headers=AUTH,
    )
    assert resposta.status_code == 200
    assert resposta.json() == {"ok": True}
    assert len(chamadas) == 1
    assert app.state.segredos.llm() is None


def test_teste_da_chave_recusada_responde_mensagem_generica(app: FastAPI) -> None:
    def post_recusado(
        url: str, headers: dict[str, str], corpo: bytes, timeout: float
    ) -> tuple[int, dict[str, str], bytes]:
        raise RuntimeError("401 para a chave chave-de-teste")

    app.state.llm_post = post_recusado
    resposta = _cliente(app).post(
        "/api/v1/settings/llm-key/teste",
        json={"api_key": "chave-de-teste", "provider": "anthropic"},
        headers=AUTH,
    )
    assert resposta.status_code == 422
    assert "chave-de-teste" not in resposta.text


def test_rf22_download_do_modelo_exige_consentimento(app: FastAPI) -> None:
    resposta = _cliente(app).post(
        "/api/v1/settings/transcription-model/download",
        json={"model": "small", "consent": False},
        headers=AUTH,
    )
    assert resposta.status_code == 422
    with Session(app.state.engine) as session:
        assert session.scalars(select(Job).where(Job.kind == "baixar_modelo")).first() is None


def test_rf22_download_do_modelo_vira_job_da_fila(app: FastAPI) -> None:
    resposta = _cliente(app).post(
        "/api/v1/settings/transcription-model/download",
        json={"model": "base", "consent": True},
        headers=AUTH,
    )
    assert resposta.status_code == 202
    with Session(app.state.engine) as session:
        job = session.get(Job, resposta.json()["job_id"])
        assert job is not None
        assert job.kind == "baixar_modelo"
        assert job.payload == {"model": "base"}


def test_rf22_put_aceita_etapas_de_edicao(app: FastAPI) -> None:
    with _cliente(app) as cliente:
        resposta = cliente.put(
            "/api/v1/settings",
            headers=AUTH,
            json={"reframe_enabled": True, "silence_cut_enabled": "true"},
        )
        assert resposta.status_code == 200, resposta.text
        valores = resposta.json()["values"]
        assert valores["reframe_enabled"] == "true"
        assert valores["silence_cut_enabled"] == "true"
        corpo = {"captions_enabled": True, "thumbnails_enabled": False}
        assert cliente.put("/api/v1/settings", headers=AUTH, json=corpo).status_code == 200


def test_rf21_rn05_settings_store_aceita_chaves_de_limpeza(app: FastAPI) -> None:
    from youchannel_engine import settings_store

    engine = app.state.engine
    assert settings_store.valor(engine, "cleanup_enabled") == "1"
    assert settings_store.valor(engine, "cleanup_raw_to_trash") == "0"
    settings_store.gravar(engine, {"cleanup_enabled": "0", "cleanup_raw_to_trash": "true"})
    assert settings_store.valor(engine, "cleanup_enabled") == "0"
    assert settings_store.valor(engine, "cleanup_raw_to_trash") == "1"
    with pytest.raises(ValueError):
        settings_store.gravar(engine, {"cleanup_enabled": "talvez"})


def test_rf21_put_aceita_chaves_de_limpeza(app: FastAPI) -> None:
    with _cliente(app) as cliente:
        resposta = cliente.put(
            "/api/v1/settings",
            headers=AUTH,
            json={"cleanup_enabled": False, "cleanup_raw_to_trash": True},
        )
        assert resposta.status_code == 200, resposta.text
        assert resposta.json()["values"]["cleanup_enabled"] == "0"
        assert resposta.json()["values"]["cleanup_raw_to_trash"] == "1"


def test_rf18_put_grava_limiar_e_duracao_do_silencio(app: FastAPI) -> None:
    with _cliente(app) as cliente:
        padrao = cliente.get("/api/v1/settings", headers=AUTH).json()["values"]
        assert padrao["silence_threshold_db"] == "-35"
        assert padrao["silence_min_duration_s"] == "0.5"
        resposta = cliente.put(
            "/api/v1/settings",
            headers=AUTH,
            json={"silence_threshold_db": "-42", "silence_min_duration_s": "0,8"},
        )
        assert resposta.status_code == 200, resposta.text
        valores = cliente.get("/api/v1/settings", headers=AUTH).json()["values"]
        assert valores["silence_threshold_db"] == "-42"
        assert valores["silence_min_duration_s"] == "0.8"
        numeros = {"silence_threshold_db": -30.5, "silence_min_duration_s": 2}
        resposta = cliente.put("/api/v1/settings", headers=AUTH, json=numeros)
        assert resposta.status_code == 200, resposta.text
        assert resposta.json()["values"]["silence_threshold_db"] == "-30.5"
        assert resposta.json()["values"]["silence_min_duration_s"] == "2"


@pytest.mark.parametrize(
    ("campo", "valor"),
    [
        ("silence_threshold_db", 5),
        ("silence_threshold_db", -120),
        ("silence_threshold_db", "nan"),
        ("silence_min_duration_s", -1),
        ("silence_min_duration_s", 120),
        ("silence_min_duration_s", "muito"),
    ],
)
def test_rf18_silencio_fora_da_faixa_e_recusado_sem_gravar(
    app: FastAPI, campo: str, valor: float | str
) -> None:
    resposta = _cliente(app).put("/api/v1/settings", json={campo: valor}, headers=AUTH)
    assert resposta.status_code == 422
    # A recusa vem da validação da faixa, não de campo desconhecido.
    assert "silêncio" in resposta.text
    with Session(app.state.engine) as session:
        assert session.get(Setting, campo) is None

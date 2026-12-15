"""Contrato do adaptador Anthropic com resposta gravada, sem chamada real (RN-02, RF-04)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from youchannel_engine.jobs.errors import QuotaExceededError, TemporaryJobError
from youchannel_engine.pipeline.metadata.anthropic import (
    ANTHROPIC_URL,
    ANTHROPIC_VERSION,
    AnthropicClient,
    LLMRejectedError,
)
from youchannel_engine.pipeline.metadata.generate import gerar_metadados
from youchannel_engine.pipeline.metadata.types import InvalidLLMOutputError

GRAVADA = Path(__file__).parent / "anthropic_resposta_youtube.json"
CHAVE = "sk-ant-teste-nao-real"
TRANSCRICAO = "Hoje vou mostrar como montar um servidor caseiro do zero."


class PostGravado:
    """Substitui o HTTP: devolve a resposta gravada e guarda o pedido para inspeção."""

    def __init__(
        self, status: int = 200, corpo: bytes | None = None, headers: dict[str, str] | None = None
    ) -> None:
        self.status = status
        self.corpo = corpo if corpo is not None else GRAVADA.read_bytes()
        self.headers = headers or {}
        self.pedidos: list[tuple[str, dict[str, str], dict[str, Any]]] = []

    def __call__(
        self, url: str, cabecalhos: dict[str, str], corpo: bytes, timeout: float
    ) -> tuple[int, dict[str, str], bytes]:
        self.pedidos.append((url, cabecalhos, json.loads(corpo)))
        return self.status, self.headers, self.corpo


def test_rn02_so_texto_ao_llm() -> None:
    post = PostGravado()
    cliente = AnthropicClient(api_key=CHAVE, post=post)

    resultado = gerar_metadados(cliente, ["youtube", "tiktok"], "pt", "gravacao.mp4", TRANSCRICAO)

    assert set(resultado) == {"youtube", "tiktok"}
    assert len(post.pedidos) == 2
    for url, cabecalhos, corpo in post.pedidos:
        assert url == ANTHROPIC_URL
        assert cabecalhos["anthropic-version"] == ANTHROPIC_VERSION
        assert cabecalhos["x-api-key"] == CHAVE
        # Corpo só com campos de texto: nenhum bloco de imagem, vídeo ou áudio (RN-02).
        assert set(corpo) == {"model", "max_tokens", "system", "messages"}
        assert isinstance(corpo["system"], str)
        assert [m["role"] for m in corpo["messages"]] == ["user"]
        assert isinstance(corpo["messages"][0]["content"], str)
        assert TRANSCRICAO in corpo["messages"][0]["content"]
        assert "gravacao.mp4" in corpo["messages"][0]["content"]
        assert CHAVE not in json.dumps(corpo)
        assert "base64" not in json.dumps(corpo)


def test_rf04_resposta_gravada_vira_metadado_da_rede() -> None:
    post = PostGravado()
    meta = AnthropicClient(api_key=CHAVE, post=post).complete("sistema", "usuario")
    resultado = gerar_metadados(
        AnthropicClient(api_key=CHAVE, post=post), ["youtube"], "pt", "a.mp4", TRANSCRICAO
    )

    assert json.loads(meta)["title"].startswith("Como montar")
    assert resultado["youtube"].hashtags == ["#servidor", "#linux"]


def test_chave_nao_aparece_na_representacao() -> None:
    assert CHAVE not in repr(AnthropicClient(api_key=CHAVE))


def test_rn06_quota_429_vira_aguardando_quota_com_retry_after() -> None:
    post = PostGravado(status=429, headers={"Retry-After": "120"})
    with pytest.raises(QuotaExceededError) as info:
        AnthropicClient(api_key=CHAVE, post=post).complete("s", "u")
    assert info.value.retry_at is not None


def test_rn06_quota_429_sem_retry_after_nao_inventa_hora() -> None:
    post = PostGravado(status=429)
    with pytest.raises(QuotaExceededError) as info:
        AnthropicClient(api_key=CHAVE, post=post).complete("s", "u")
    assert info.value.retry_at is None


def test_rn06_erro_5xx_e_temporario() -> None:
    with pytest.raises(TemporaryJobError):
        AnthropicClient(api_key=CHAVE, post=PostGravado(status=503)).complete("s", "u")


def test_rn06_recusa_4xx_e_definitiva() -> None:
    with pytest.raises(LLMRejectedError):
        AnthropicClient(api_key=CHAVE, post=PostGravado(status=401)).complete("s", "u")


def test_rf04_resposta_fora_do_formato_e_temporaria() -> None:
    corpo_sem_texto = json.dumps({"content": [{"type": "tool_use"}]}).encode()
    cliente = AnthropicClient(api_key=CHAVE, post=PostGravado(corpo=corpo_sem_texto))
    with pytest.raises(InvalidLLMOutputError):
        gerar_metadados(cliente, ["youtube"], "pt", "a.mp4", TRANSCRICAO)

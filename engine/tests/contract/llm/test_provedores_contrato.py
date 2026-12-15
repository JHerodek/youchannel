"""Contrato dos provedores de LLM com respostas gravadas, sem chamada real (RN-02, RF-04, RN-06)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from youchannel_engine.jobs.errors import QuotaExceededError, TemporaryJobError
from youchannel_engine.pipeline.metadata.factory import criar_cliente
from youchannel_engine.pipeline.metadata.generate import gerar_metadados
from youchannel_engine.pipeline.metadata.http import LLMRejectedError
from youchannel_engine.pipeline.metadata.types import InvalidLLMOutputError

PASTA = Path(__file__).parent
GRAVADAS = {
    "anthropic": PASTA / "anthropic_resposta_youtube.json",
    "openai": PASTA / "openai_resposta_youtube.json",
    "gemini": PASTA / "gemini_resposta_youtube.json",
}
# Cabeçalho que leva a chave em cada provedor.
CABECALHO_DA_CHAVE = {
    "anthropic": "x-api-key",
    "openai": "authorization",
    "gemini": "x-goog-api-key",
}
MODELO = "claude-sonnet-5-5"  # Modelo de teste: a chamada é gravada, nada sai da máquina.
CHAVE = "chave-de-teste-nao-real"
TRANSCRICAO = "Hoje vou mostrar como montar um servidor caseiro do zero."
# Campos que indicariam mídia no corpo: não podem aparecer em nenhum provedor (RN-02).
CAMPOS_DE_MIDIA = {"inline_data", "image_url", "input_audio", "file_data", "video", "audio"}
PROVEDORES = list(GRAVADAS)


class PostGravado:
    """Substitui o HTTP: devolve a resposta gravada e guarda o pedido para inspeção."""

    def __init__(
        self,
        provedor: str,
        status: int = 200,
        corpo: bytes | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        self.status = status
        self.corpo = corpo if corpo is not None else GRAVADAS[provedor].read_bytes()
        self.headers = headers or {}
        self.pedidos: list[tuple[str, dict[str, str], Any]] = []

    def __call__(
        self, url: str, cabecalhos: dict[str, str], corpo: bytes, timeout: float
    ) -> tuple[int, dict[str, str], bytes]:
        self.pedidos.append((url, cabecalhos, json.loads(corpo)))
        return self.status, self.headers, self.corpo


def _chaves(valor: object) -> set[str]:
    if isinstance(valor, dict):
        return set(valor) | set().union(*(_chaves(v) for v in valor.values()))
    if isinstance(valor, list):
        return set().union(*(_chaves(v) for v in valor)) if valor else set()
    return set()


@pytest.mark.parametrize("provedor", PROVEDORES)
def test_rn02_so_texto_ao_llm(provedor: str) -> None:
    post = PostGravado(provedor)
    cliente = criar_cliente(provedor, CHAVE, MODELO, post=post)

    resultado = gerar_metadados(cliente, ["youtube", "tiktok"], "pt", "gravacao.mp4", TRANSCRICAO)

    assert set(resultado) == {"youtube", "tiktok"}
    assert len(post.pedidos) == 2
    for url, cabecalhos, corpo in post.pedidos:
        assert url.startswith("https://")
        assert CABECALHO_DA_CHAVE[provedor] in cabecalhos
        assert _chaves(corpo) & CAMPOS_DE_MIDIA == set()
        texto_do_pedido = json.dumps(corpo, ensure_ascii=False)
        assert TRANSCRICAO in texto_do_pedido
        assert "gravacao.mp4" in texto_do_pedido
        assert CHAVE not in texto_do_pedido  # a chave vai só no cabeçalho
        assert "base64" not in texto_do_pedido


@pytest.mark.parametrize("provedor", PROVEDORES)
def test_rf04_resposta_gravada_vira_metadado_da_rede(provedor: str) -> None:
    cliente = criar_cliente(provedor, CHAVE, MODELO, post=PostGravado(provedor))
    resultado = gerar_metadados(cliente, ["youtube"], "pt", "a.mp4", TRANSCRICAO)
    assert resultado["youtube"].title.startswith("Como montar")
    assert resultado["youtube"].hashtags == ["#servidor", "#linux"]


@pytest.mark.parametrize("provedor", PROVEDORES)
def test_rn06_quota_429_vira_aguardando_quota(provedor: str) -> None:
    post = PostGravado(provedor, status=429, headers={"Retry-After": "120"})
    with pytest.raises(QuotaExceededError) as info:
        criar_cliente(provedor, CHAVE, MODELO, post=post).complete("s", "u")
    assert info.value.retry_at is not None


@pytest.mark.parametrize("provedor", PROVEDORES)
def test_rn06_quota_429_sem_retry_after_nao_inventa_hora(provedor: str) -> None:
    with pytest.raises(QuotaExceededError) as info:
        criar_cliente(provedor, CHAVE, MODELO, post=PostGravado(provedor, status=429)).complete(
            "s", "u"
        )
    assert info.value.retry_at is None


@pytest.mark.parametrize("provedor", PROVEDORES)
def test_rn06_erro_5xx_e_temporario(provedor: str) -> None:
    with pytest.raises(TemporaryJobError):
        criar_cliente(provedor, CHAVE, MODELO, post=PostGravado(provedor, status=503)).complete(
            "s", "u"
        )


@pytest.mark.parametrize("provedor", PROVEDORES)
def test_rn06_recusa_4xx_e_definitiva(provedor: str) -> None:
    with pytest.raises(LLMRejectedError):
        criar_cliente(provedor, CHAVE, MODELO, post=PostGravado(provedor, status=401)).complete(
            "s", "u"
        )


@pytest.mark.parametrize("provedor", PROVEDORES)
def test_rf04_resposta_sem_texto_e_temporaria(provedor: str) -> None:
    cliente = criar_cliente(provedor, CHAVE, MODELO, post=PostGravado(provedor, corpo=b"{}"))
    with pytest.raises(InvalidLLMOutputError):
        gerar_metadados(cliente, ["youtube"], "pt", "a.mp4", TRANSCRICAO)


@pytest.mark.parametrize("provedor", PROVEDORES)
def test_rf04_resposta_que_nao_e_json_e_temporaria(provedor: str) -> None:
    cliente = criar_cliente(provedor, CHAVE, MODELO, post=PostGravado(provedor, corpo=b"<html>"))
    with pytest.raises(InvalidLLMOutputError):
        cliente.complete("s", "u")


@pytest.mark.parametrize("provedor", PROVEDORES)
def test_chave_nao_aparece_na_representacao(provedor: str) -> None:
    assert CHAVE not in repr(criar_cliente(provedor, CHAVE, MODELO))


def test_rf04_provedor_desconhecido_falha() -> None:
    with pytest.raises(ValueError, match="desconhecido"):
        criar_cliente("cohere", CHAVE, MODELO)


def test_rf04_openai_e_gemini_exigem_modelo() -> None:
    with pytest.raises(ValueError, match="modelo"):
        criar_cliente("openai", CHAVE)
    with pytest.raises(ValueError, match="modelo"):
        criar_cliente("gemini", CHAVE)


def test_rnf07_gemini_recusa_modelo_que_quebra_a_url() -> None:
    with pytest.raises(ValueError, match="inválido"):
        criar_cliente("gemini", CHAVE, "../outro/caminho")

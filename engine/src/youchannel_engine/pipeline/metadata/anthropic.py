"""Adaptador do LLM Claude (Anthropic Messages API). A chave fica só em memória (RN-08)."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from youchannel_engine.jobs.errors import QuotaExceededError, TemporaryJobError
from youchannel_engine.pipeline.metadata.types import InvalidLLMOutputError

ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
ANTHROPIC_VERSION = "2023-06-01"
DEFAULT_MODEL = "claude-sonnet-5-5"
MAX_TOKENS = 2048
TIMEOUT_SECONDS = 60.0

# (url, cabeçalhos, corpo, timeout) -> (status, cabeçalhos da resposta, corpo da resposta)
Post = Callable[[str, dict[str, str], bytes, float], tuple[int, Mapping[str, str], bytes]]


class LLMRejectedError(Exception):
    """O LLM recusou a chamada (chave, modelo ou corpo inválidos). Falha definitiva."""


def _post_urllib(
    url: str, cabecalhos: dict[str, str], corpo: bytes, timeout: float
) -> tuple[int, Mapping[str, str], bytes]:
    pedido = urllib.request.Request(url, data=corpo, headers=cabecalhos, method="POST")
    try:
        with urllib.request.urlopen(pedido, timeout=timeout) as resposta:  # noqa: S310 - URL fixa HTTPS
            return resposta.status, dict(resposta.headers), resposta.read()
    except urllib.error.HTTPError as erro:
        return erro.code, dict(erro.headers), erro.read()
    except (urllib.error.URLError, TimeoutError) as erro:
        raise TemporaryJobError(f"falha de rede ao falar com o LLM: {erro}") from erro


@dataclass(frozen=True, slots=True)
class AnthropicClient:
    api_key: str = field(repr=False)
    model: str = DEFAULT_MODEL
    post: Post = field(default=_post_urllib, repr=False)

    def complete(self, system: str, user: str) -> str:
        corpo = json.dumps(
            {
                "model": self.model,
                "max_tokens": MAX_TOKENS,
                "system": system,
                "messages": [{"role": "user", "content": user}],
            }
        ).encode("utf-8")
        cabecalhos = {
            "content-type": "application/json",
            "x-api-key": self.api_key,
            "anthropic-version": ANTHROPIC_VERSION,
        }
        status, respostas, dados = self.post(ANTHROPIC_URL, cabecalhos, corpo, TIMEOUT_SECONDS)
        return _texto_da_resposta(status, respostas, dados)


def _texto_da_resposta(status: int, cabecalhos: Mapping[str, str], dados: bytes) -> str:
    if status == 429:
        raise QuotaExceededError("quota do LLM esgotada", _renovacao(cabecalhos))
    if status >= 500:
        raise TemporaryJobError(f"LLM indisponível (HTTP {status})")
    if status != 200:
        raise LLMRejectedError(f"LLM recusou a chamada (HTTP {status})")
    try:
        corpo = json.loads(dados)
    except json.JSONDecodeError as erro:
        raise InvalidLLMOutputError("resposta do LLM não é JSON") from erro
    blocos = corpo.get("content") if isinstance(corpo, dict) else None
    if not isinstance(blocos, list):
        raise InvalidLLMOutputError("resposta do LLM sem blocos de conteúdo")
    textos = [b.get("text", "") for b in blocos if isinstance(b, dict) and b.get("type") == "text"]
    if not textos:
        raise InvalidLLMOutputError("resposta do LLM sem texto")
    return "".join(textos)


def _renovacao(cabecalhos: Mapping[str, str]) -> datetime | None:
    """Usa o cabeçalho retry-after (segundos) quando a API informa; senão, o padrão de 1 h."""
    bruto = {k.lower(): v for k, v in cabecalhos.items()}.get("retry-after", "")
    try:
        segundos = int(bruto)
    except ValueError:
        return None
    return datetime.now(UTC) + timedelta(seconds=max(segundos, 0))

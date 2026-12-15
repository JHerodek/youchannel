"""Adaptador do LLM Claude (Anthropic Messages API). A chave fica só em memória (RN-08)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field

from youchannel_engine.pipeline.metadata.http import (
    TIMEOUT_SECONDS,
    Post,
    le_json,
    post_urllib,
    verifica_status,
)
from youchannel_engine.pipeline.metadata.types import InvalidLLMOutputError

ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
ANTHROPIC_VERSION = "2023-06-01"
DEFAULT_MODEL = "claude-sonnet-5-5"
MAX_TOKENS = 2048


@dataclass(frozen=True, slots=True)
class AnthropicClient:
    api_key: str = field(repr=False)
    model: str = DEFAULT_MODEL
    post: Post = field(default=post_urllib, repr=False)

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
        verifica_status(status, respostas)
        return _texto(le_json(dados))


def _texto(corpo: object) -> str:
    blocos = corpo.get("content") if isinstance(corpo, dict) else None
    if not isinstance(blocos, list):
        raise InvalidLLMOutputError("resposta do LLM sem blocos de conteúdo")
    textos = [b.get("text", "") for b in blocos if isinstance(b, dict) and b.get("type") == "text"]
    if not textos:
        raise InvalidLLMOutputError("resposta do LLM sem texto")
    return "".join(textos)

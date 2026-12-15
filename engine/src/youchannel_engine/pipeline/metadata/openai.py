"""Adaptador da OpenAI (Chat Completions). Só texto no corpo; chave só no cabeçalho."""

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

OPENAI_URL = "https://api.openai.com/v1/chat/completions"


@dataclass(frozen=True, slots=True)
class OpenAIClient:
    api_key: str = field(repr=False)
    model: str
    post: Post = field(default=post_urllib, repr=False)

    def complete(self, system: str, user: str) -> str:
        corpo = json.dumps(
            {
                "model": self.model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                "response_format": {"type": "json_object"},
            }
        ).encode("utf-8")
        cabecalhos = {
            "content-type": "application/json",
            "authorization": f"Bearer {self.api_key}",
        }
        status, respostas, dados = self.post(OPENAI_URL, cabecalhos, corpo, TIMEOUT_SECONDS)
        verifica_status(status, respostas)
        return _texto(le_json(dados))


def _texto(corpo: object) -> str:
    escolhas = corpo.get("choices") if isinstance(corpo, dict) else None
    if not isinstance(escolhas, list) or not escolhas or not isinstance(escolhas[0], dict):
        raise InvalidLLMOutputError("resposta da OpenAI sem escolhas")
    mensagem = escolhas[0].get("message")
    texto = mensagem.get("content") if isinstance(mensagem, dict) else None
    if not isinstance(texto, str):
        raise InvalidLLMOutputError("resposta da OpenAI sem texto")
    return texto

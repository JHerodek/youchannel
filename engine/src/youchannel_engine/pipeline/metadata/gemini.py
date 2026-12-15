"""Adaptador do Google Gemini (generateContent). Só texto no corpo; chave só no cabeçalho."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from youchannel_engine.pipeline.metadata.http import (
    TIMEOUT_SECONDS,
    Post,
    le_json,
    post_urllib,
    verifica_status,
)
from youchannel_engine.pipeline.metadata.types import InvalidLLMOutputError

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent"
_MODELO_VALIDO = re.compile(r"[A-Za-z0-9._-]+")


@dataclass(frozen=True, slots=True)
class GeminiClient:
    api_key: str = field(repr=False)
    model: str
    post: Post = field(default=post_urllib, repr=False)

    def __post_init__(self) -> None:
        # O nome do modelo entra no caminho da URL: só caracteres seguros.
        if not _MODELO_VALIDO.fullmatch(self.model):
            raise ValueError(f"nome de modelo inválido: {self.model!r}")

    def complete(self, system: str, user: str) -> str:
        corpo = json.dumps(
            {
                "systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": user}]}],
                "generationConfig": {"responseMimeType": "application/json"},
            }
        ).encode("utf-8")
        cabecalhos = {"content-type": "application/json", "x-goog-api-key": self.api_key}
        url = GEMINI_URL.format(modelo=self.model)
        status, respostas, dados = self.post(url, cabecalhos, corpo, TIMEOUT_SECONDS)
        verifica_status(status, respostas)
        return _texto(le_json(dados))


def _texto(corpo: object) -> str:
    candidatos = corpo.get("candidates") if isinstance(corpo, dict) else None
    if not isinstance(candidatos, list) or not candidatos or not isinstance(candidatos[0], dict):
        raise InvalidLLMOutputError("resposta do Gemini sem candidatos")
    conteudo = candidatos[0].get("content")
    partes = conteudo.get("parts") if isinstance(conteudo, dict) else None
    if not isinstance(partes, list):
        raise InvalidLLMOutputError("resposta do Gemini sem partes")
    textos = [p.get("text", "") for p in partes if isinstance(p, dict) and "text" in p]
    if not textos:
        raise InvalidLLMOutputError("resposta do Gemini sem texto")
    return "".join(textos)

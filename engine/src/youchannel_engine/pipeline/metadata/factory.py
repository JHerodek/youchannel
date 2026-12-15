"""Escolha do provedor de LLM pela configuração (RF-04). A chave é entregue por chamada."""

from __future__ import annotations

from sqlalchemy import Engine
from sqlalchemy.orm import Session

from youchannel_engine.db.models import Setting
from youchannel_engine.pipeline.metadata.anthropic import DEFAULT_MODEL, AnthropicClient
from youchannel_engine.pipeline.metadata.gemini import GeminiClient
from youchannel_engine.pipeline.metadata.http import Post, post_urllib
from youchannel_engine.pipeline.metadata.openai import OpenAIClient
from youchannel_engine.pipeline.metadata.types import LLMClient

PROVEDORES: tuple[str, ...] = ("anthropic", "openai", "gemini")
PROVEDOR_PADRAO = "anthropic"
SETTING_PROVIDER = "llm_provider"
SETTING_MODEL = "llm_model"


def criar_cliente(
    provedor: str, chave: str, modelo: str | None = None, post: Post = post_urllib
) -> LLMClient:
    if provedor == "anthropic":
        return AnthropicClient(api_key=chave, model=modelo or DEFAULT_MODEL, post=post)
    if provedor == "openai":
        if not modelo:
            raise ValueError("a OpenAI precisa de um modelo configurado")
        return OpenAIClient(api_key=chave, model=modelo, post=post)
    if provedor == "gemini":
        if not modelo:
            raise ValueError("o Gemini precisa de um modelo configurado")
        return GeminiClient(api_key=chave, model=modelo, post=post)
    raise ValueError(f"provedor de LLM desconhecido: {provedor!r}")


def configuracao_llm(engine: Engine) -> tuple[str, str | None]:
    """Provedor e modelo das Configurações. Sem configuração, Anthropic com o modelo padrão."""
    with Session(engine) as session:
        provedor = session.get(Setting, SETTING_PROVIDER)
        modelo = session.get(Setting, SETTING_MODEL)
    nome = provedor.value if provedor is not None and provedor.value else PROVEDOR_PADRAO
    return nome, (modelo.value if modelo is not None and modelo.value else None)

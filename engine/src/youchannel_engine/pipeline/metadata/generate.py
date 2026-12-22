"""Gera os metadados de cada rede a partir de texto e valida a resposta do LLM."""

from __future__ import annotations

import json
from collections.abc import Iterable
from typing import TypeGuard

from youchannel_engine.pipeline.metadata.json_text import decodifica_json
from youchannel_engine.pipeline.metadata.prompts import monta_prompt
from youchannel_engine.pipeline.metadata.types import (
    InvalidLLMOutputError,
    LLMClient,
    Network,
    NetworkMetadata,
)


def interpreta_resposta(bruta: str) -> NetworkMetadata:
    """Valida o JSON devolvido pelo LLM. Qualquer desvio do formato vira InvalidLLMOutputError."""
    try:
        dados = decodifica_json(bruta)
    except json.JSONDecodeError as exc:
        raise InvalidLLMOutputError("resposta do LLM não é JSON") from exc
    if not isinstance(dados, dict):
        raise InvalidLLMOutputError("resposta do LLM não é um objeto JSON")
    titulo = dados.get("title")
    descricao = dados.get("description")
    hashtags = dados.get("hashtags")
    tags = dados.get("tags")
    if not isinstance(titulo, str) or not titulo.strip():
        raise InvalidLLMOutputError("campo 'title' ausente ou vazio")
    if not isinstance(descricao, str):
        raise InvalidLLMOutputError("campo 'description' inválido")
    if not _lista_de_texto(hashtags) or not _lista_de_texto(tags):
        raise InvalidLLMOutputError("campos 'hashtags' e 'tags' devem ser listas de texto")
    return NetworkMetadata(
        title=titulo.strip(),
        description=descricao,
        hashtags=[h.strip() for h in hashtags],
        tags=[t.strip() for t in tags],
    )


def _lista_de_texto(valor: object) -> TypeGuard[list[str]]:
    return isinstance(valor, list) and all(isinstance(v, str) for v in valor)


def gerar_metadados(
    client: LLMClient,
    redes: Iterable[Network],
    idioma: str,
    titulo_original: str,
    transcricao: str,
) -> dict[Network, NetworkMetadata]:
    """Uma chamada ao LLM por rede. Só texto entra no corpo (RN-02)."""
    resultado: dict[Network, NetworkMetadata] = {}
    for rede in redes:
        sistema, usuario = monta_prompt(rede, idioma, titulo_original, transcricao)
        resultado[rede] = interpreta_resposta(client.complete(sistema, usuario))
    return resultado

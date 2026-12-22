"""Prompts e validação da análise de comentários (RF-33, RN-18).

Ao LLM vai só o texto dos comentários, numerados de 1 a N para a volta (o ID do comentário no banco
não sai do app). As contagens são feitas aqui, a partir da resposta validada; o LLM não conta.
"""

from __future__ import annotations

import json
from typing import Any

from youchannel_engine.pipeline.metadata.json_text import decodifica_json
from youchannel_engine.pipeline.metadata.types import InvalidLLMOutputError

CATEGORIAS: tuple[str, ...] = (
    "critica",
    "sugestao",
    "pedido_de_tema",
    "pergunta",
    "elogio",
    "outro",
)
CATEGORIA_DE_TEMA = "pedido_de_tema"
EXEMPLOS_POR_TEMA = 3


def _linhas(textos: list[str]) -> str:
    # Uma linha por comentário; quebras de linha do texto viram espaço (numeração intacta).
    return "\n".join(f"{n}. {' '.join(t.split())}" for n, t in enumerate(textos, start=1))


def prompt_de_classificacao(textos: list[str]) -> tuple[str, str]:
    sistema = (
        "Você classifica comentários de vídeos de um canal. Responda só com JSON válido, "
        "no formato "
        '{"classificacoes": [{"n": <número do comentário>, "categoria": <uma de: '
        + ", ".join(CATEGORIAS)
        + ">}]}. Classifique todos os comentários, um por número."
    )
    return sistema, _linhas(textos)


def prompt_de_temas(textos: list[str]) -> tuple[str, str]:
    sistema = (
        "Você agrupa pedidos de tema feitos por espectadores em temas curtos. "
        "Responda só com JSON válido, no formato "
        '{"temas": [{"tema": <texto curto>, "n": [<números dos comentários>]}]}.'
    )
    return sistema, _linhas(textos)


def _objeto(bruta: str) -> dict[str, Any]:
    try:
        dados = decodifica_json(bruta)
    except json.JSONDecodeError as exc:
        raise InvalidLLMOutputError("resposta do LLM não é JSON") from exc
    if not isinstance(dados, dict):
        raise InvalidLLMOutputError("resposta do LLM não é um objeto JSON")
    return dados


def _numero_valido(valor: object, total: int) -> int:
    if isinstance(valor, bool) or not isinstance(valor, int) or not 1 <= valor <= total:
        raise InvalidLLMOutputError("número de comentário fora da lista enviada")
    return valor


def interpreta_classificacao(bruta: str, total: int) -> dict[int, str]:
    """Categoria por número do comentário. Todos os números vêm, com categoria conhecida."""
    itens = _objeto(bruta).get("classificacoes")
    if not isinstance(itens, list):
        raise InvalidLLMOutputError("campo 'classificacoes' ausente")
    resultado: dict[int, str] = {}
    for item in itens:
        if not isinstance(item, dict):
            raise InvalidLLMOutputError("item de classificação inválido")
        n = _numero_valido(item.get("n"), total)
        categoria = item.get("categoria")
        if categoria not in CATEGORIAS:
            raise InvalidLLMOutputError("categoria fora da lista")
        resultado[n] = str(categoria)
    if len(resultado) != total:
        raise InvalidLLMOutputError("nem todos os comentários foram classificados")
    return resultado


def interpreta_temas(bruta: str, total: int) -> list[tuple[str, list[int]]]:
    """Temas com os números dos comentários de cada um (sem repetição dentro do tema)."""
    itens = _objeto(bruta).get("temas")
    if not isinstance(itens, list):
        raise InvalidLLMOutputError("campo 'temas' ausente")
    temas: list[tuple[str, list[int]]] = []
    for item in itens:
        if not isinstance(item, dict):
            raise InvalidLLMOutputError("item de tema inválido")
        nome = item.get("tema")
        numeros = item.get("n")
        if not isinstance(nome, str) or not nome.strip() or not isinstance(numeros, list):
            raise InvalidLLMOutputError("tema sem nome ou sem números")
        ns = sorted({_numero_valido(n, total) for n in numeros})
        if ns:
            temas.append((nome.strip(), ns))
    return temas

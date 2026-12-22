"""Decodifica o JSON da resposta do LLM, que às vezes vem cercado de markdown ou de texto."""

from __future__ import annotations

import json
from typing import Any


def decodifica_json(bruta: str) -> Any:
    """O JSON da resposta inteira ou, se ela não for JSON, o do primeiro objeto contido nela.

    Sem objeto válido a partir da primeira chave, levanta `json.JSONDecodeError`.
    """
    try:
        return json.loads(bruta)
    except json.JSONDecodeError:
        inicio = bruta.find("{")
        if inicio < 0:
            raise
        return json.JSONDecoder().raw_decode(bruta, inicio)[0]

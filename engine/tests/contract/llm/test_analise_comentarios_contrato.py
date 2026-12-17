"""Contrato da análise de comentários (RF-33, F6-2-T03): respostas gravadas do LLM, sem rede.

Cobre o formato validado da classificação e dos temas. O parse por provedor já é coberto por
`test_provedores_contrato.py`.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from youchannel_engine.comments.analysis.analise import (
    interpreta_classificacao,
    interpreta_temas,
)
from youchannel_engine.pipeline.metadata.types import InvalidLLMOutputError

PASTA = Path(__file__).parent


def _gravado(nome: str) -> str:
    return (PASTA / nome).read_text(encoding="utf-8")


def test_rf33_classificacao_gravada_valida() -> None:
    mapa = interpreta_classificacao(_gravado("analise_classificacao_comentarios.json"), 6)
    assert mapa[1] == "pedido_de_tema"
    assert set(mapa) == {1, 2, 3, 4, 5, 6}


def test_rf33_temas_gravados_validos() -> None:
    temas = interpreta_temas(_gravado("analise_temas_comentarios.json"), 6)
    assert temas == [("edição no celular", [1, 2, 3])]


def test_rf33_categoria_fora_da_lista_e_recusada() -> None:
    bruta = json.dumps({"classificacoes": [{"n": 1, "categoria": "spam"}]})
    with pytest.raises(InvalidLLMOutputError):
        interpreta_classificacao(bruta, 1)


def test_rf33_numero_fora_da_lista_e_recusado() -> None:
    bruta = json.dumps({"temas": [{"tema": "x", "n": [9]}]})
    with pytest.raises(InvalidLLMOutputError):
        interpreta_temas(bruta, 3)


def test_rf33_classificacao_incompleta_e_recusada() -> None:
    bruta = json.dumps({"classificacoes": [{"n": 1, "categoria": "elogio"}]})
    with pytest.raises(InvalidLLMOutputError):
        interpreta_classificacao(bruta, 2)

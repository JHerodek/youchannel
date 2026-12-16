"""Chaves entregues pelo main a cada sessão do motor (RN-08).

Só memória: a chave do LLM nunca vai ao SQLite, a log ou a arquivo. Se o motor reiniciar, o main
a entrega de novo a partir do cofre do sistema.
"""

from __future__ import annotations


class SegredosEmMemoria:
    def __init__(self) -> None:
        self._llm: str | None = None

    def definir_llm(self, chave: str) -> None:
        self._llm = chave

    def llm(self) -> str | None:
        return self._llm

    def __repr__(self) -> str:
        return "SegredosEmMemoria(<ocultos>)"

"""Chaves entregues pelo main a cada sessão do motor (RN-08).

Só memória: a chave do LLM e os tokens das redes nunca vão ao SQLite, a log, a arquivo nem ao
payload de job. Se o motor reiniciar, o main entrega tudo de novo a partir do cofre do sistema.
"""

from __future__ import annotations

import threading
from datetime import UTC, datetime

from youchannel_engine.jobs.errors import TemporaryJobError


class SegredosEmMemoria:
    def __init__(self) -> None:
        self._llm: str | None = None
        self._tokens: dict[str, tuple[str, datetime]] = {}
        self._trava = threading.Lock()

    def definir_llm(self, chave: str) -> None:
        self._llm = chave

    def llm(self) -> str | None:
        return self._llm

    def definir_token(self, rede: str, token: str, expira_em: datetime) -> None:
        """Guarda o access token da rede e até quando ele vale (o main o renova e reenvia)."""
        if expira_em.tzinfo is None:
            expira_em = expira_em.replace(tzinfo=UTC)
        with self._trava:
            self._tokens[rede] = (token, expira_em)

    def token_de(self, rede: str) -> str:
        """Token válido da rede; sem ele o job tenta de novo depois, quando o main reenviar."""
        with self._trava:
            guardado = self._tokens.get(rede)
        if guardado is None:
            raise TemporaryJobError(f"token de {rede} ainda não entregue pelo app")
        token, expira_em = guardado
        if expira_em <= datetime.now(UTC):
            raise TemporaryJobError(f"token de {rede} expirado: aguardando renovação pelo app")
        return token

    def __repr__(self) -> str:
        return "SegredosEmMemoria(<ocultos>)"

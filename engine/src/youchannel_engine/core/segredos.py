"""Chaves entregues pelo main a cada sessão do motor (RN-08).

Só memória: a chave do LLM e os tokens das redes nunca vão ao SQLite, a log, a arquivo nem ao
payload de job. Se o motor reiniciar, o main entrega tudo de novo a partir do cofre do sistema.
"""

from __future__ import annotations

import threading
from datetime import UTC, datetime

from youchannel_engine.jobs.errors import TemporaryJobError
from youchannel_engine.pipeline.metadata.factory import PROVEDOR_PADRAO


class SegredosEmMemoria:
    def __init__(self) -> None:
        self._llm: dict[str, str] = {}
        self._tokens: dict[int, tuple[str, datetime]] = {}
        self._recusados: dict[int, str] = {}
        self._trava = threading.Lock()

    def definir_llm(self, chave: str, provedor: str = PROVEDOR_PADRAO) -> None:
        """Guarda a chave do provedor: uma nunca é enviada no lugar da outra."""
        self._llm[provedor] = chave

    def llm(self, provedor: str = PROVEDOR_PADRAO) -> str | None:
        return self._llm.get(provedor)

    def definir_token(
        self, conta_id: int, token: str, expira_em: datetime, renovado: bool = False
    ) -> None:
        """Guarda o access token da conta e até quando ele vale (o main o renova e reenvia).

        O token é por conta, não por rede: duas contas da mesma rede têm tokens distintos.
        """
        if expira_em.tzinfo is None:
            expira_em = expira_em.replace(tzinfo=UTC)
        with self._trava:
            self._tokens[conta_id] = (token, expira_em)
            # A renovação forçada vale mesmo se a rede devolver o mesmo access token (R17-03).
            if renovado or self._recusados.get(conta_id) != token:
                self._recusados.pop(conta_id, None)

    def recusar_token(self, conta_id: int, token: str) -> None:
        """A rede recusou este token (401): não se usa de novo até o main renovar (R17-03)."""
        with self._trava:
            self._recusados[conta_id] = token

    def token_recusado(self, conta_id: int) -> bool:
        with self._trava:
            return conta_id in self._recusados

    def descartar_token(self, conta_id: int) -> None:
        """Apaga o token da conta (desconexão): a memória do motor não o guarda mais (D4-1)."""
        with self._trava:
            self._tokens.pop(conta_id, None)
            self._recusados.pop(conta_id, None)

    def token_de(self, conta_id: int) -> str:
        """Token válido da conta; sem ele o job tenta de novo depois, quando o main reenviar."""
        with self._trava:
            guardado = self._tokens.get(conta_id)
            recusado = self._recusados.get(conta_id)
        if guardado is None:
            raise TemporaryJobError(f"token da conta {conta_id} ainda não entregue pelo app")
        token, expira_em = guardado
        if token == recusado:
            raise TemporaryJobError(
                f"token da conta {conta_id} recusado pela rede: aguardando renovação pelo app"
            )
        if expira_em <= datetime.now(UTC):
            raise TemporaryJobError(
                f"token da conta {conta_id} expirado: aguardando renovação pelo app"
            )
        return token

    def __repr__(self) -> str:
        return "SegredosEmMemoria(<ocultos>)"

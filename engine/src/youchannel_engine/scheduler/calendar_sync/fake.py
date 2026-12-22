"""Agenda do Google em memória, para testes e para o modo de teste do motor (sem rede).

Imita o que importa para o ciclo de sincronização: eventos com `etag`/`updated`, syncToken
incremental, cancelados em toda listagem (`showDeleted=true`), 410 quando o token expira e 404
quando a agenda some.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from youchannel_engine.publishers.google_calendar import ErroHttpDaAgenda
from youchannel_engine.scheduler.calendar_sync.api import SyncTokenExpirada


class AgendaFalsaDoGoogle:
    """Uma agenda com eventos; cada alteração avança o relógio e a sequência do syncToken."""

    def __init__(self, inicio: datetime | None = None) -> None:
        self._agora = inicio or datetime(2026, 12, 17, 12, 0, tzinfo=UTC)
        self._sequencia = 0
        self._eventos: dict[str, dict[str, Any]] = {}
        self._alterados_em: dict[str, int] = {}
        self._contador = 0
        self.agenda_sumiu = False
        self.token_expirado = False

    # --- Ferramentas de teste: mudanças feitas "no Google", pela pessoa ------------------

    def avancar(self, segundos: int = 60) -> None:
        self._agora += timedelta(seconds=segundos)

    def editar_no_google(self, evento_id: str, **campos: Any) -> None:
        self.avancar()
        evento = self._eventos[evento_id]
        evento.update(campos)
        self._marcar(evento_id)

    def apagar_no_google(self, evento_id: str) -> None:
        self.avancar()
        self._eventos[evento_id]["status"] = "cancelled"
        self._marcar(evento_id)

    def eventos_ativos(self) -> dict[str, dict[str, Any]]:
        return {k: v for k, v in self._eventos.items() if v.get("status") != "cancelled"}

    def evento(self, evento_id: str) -> dict[str, Any]:
        return self._eventos[evento_id]

    # --- Interface do ClienteRemoto -------------------------------------------------------

    def listar(self, sync_token: str | None) -> tuple[list[dict[str, Any]], str]:
        if self.agenda_sumiu:
            raise ErroHttpDaAgenda(404)
        if sync_token is None:
            # O cliente real pede `showDeleted=true`: a listagem completa traz os cancelados.
            return [dict(e) for e in self._eventos.values()], self._token()
        if self.token_expirado:
            raise SyncTokenExpirada()
        desde = int(sync_token)
        alterados = [dict(self._eventos[i]) for i, seq in self._alterados_em.items() if seq > desde]
        return alterados, self._token()

    def inserir(self, corpo: dict[str, Any]) -> dict[str, Any]:
        self.avancar()
        self._contador += 1
        # Como o Google: aceita o ID enviado e recusa o repetido, mesmo de evento apagado.
        evento_id = str(corpo.get("id") or f"evento{self._contador}")
        if evento_id in self._eventos:
            raise ErroHttpDaAgenda(409)
        self._eventos[evento_id] = {**corpo, "id": evento_id, "status": "confirmed"}
        self._marcar(evento_id)
        return dict(self._eventos[evento_id])

    def obter(self, evento_id: str) -> dict[str, Any]:
        if evento_id not in self._eventos:
            raise ErroHttpDaAgenda(404)
        return dict(self._eventos[evento_id])

    def atualizar(self, evento_id: str, corpo: dict[str, Any]) -> dict[str, Any]:
        self.avancar()
        if evento_id not in self._eventos:
            raise ErroHttpDaAgenda(404)
        self._eventos[evento_id].update(corpo)
        self._marcar(evento_id)
        return dict(self._eventos[evento_id])

    def apagar(self, evento_id: str) -> None:
        self.avancar()
        if evento_id not in self._eventos:
            raise ErroHttpDaAgenda(404)
        self._eventos[evento_id]["status"] = "cancelled"
        self._marcar(evento_id)

    # --- Internos -------------------------------------------------------------------------

    def _marcar(self, evento_id: str) -> None:
        self._sequencia += 1
        evento = self._eventos[evento_id]
        evento["updated"] = self._agora.isoformat().replace("+00:00", "Z")
        evento["etag"] = f'"{self._sequencia}"'
        self._alterados_em[evento_id] = self._sequencia

    def _token(self) -> str:
        return str(self._sequencia)

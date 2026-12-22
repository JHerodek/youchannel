"""Cliente REST da agenda "YouChannel" para o ciclo de sincronização (RF-31, RN-19).

Recebe o `ChamadaHttp` injetado e o token por chamada: o token nunca é gravado (RN-08).
Só fala com o calendário que recebe: nenhum outro calendário é listado ou alterado.
"""

from __future__ import annotations

import urllib.parse
from typing import Any

from youchannel_engine.publishers.google_calendar import (
    ChamadaHttp,
    ErroHttpDaAgenda,
)

URL_CALENDARIOS = "https://www.googleapis.com/calendar/v3/calendars"


class SyncTokenExpirada(Exception):
    """O Google respondeu 410: o syncToken não vale mais e é preciso listar tudo de novo."""


def _url_eventos(calendario_id: str, evento_id: str | None = None) -> str:
    base = f"{URL_CALENDARIOS}/{urllib.parse.quote(calendario_id, safe='')}/events"
    if evento_id is None:
        return base
    return f"{base}/{urllib.parse.quote(evento_id, safe='')}"


def _anular_campo_oposto(corpo: dict[str, Any]) -> dict[str, Any]:
    """Cópia do corpo com `date`/`dateTime` oposto nulo em `start` e `end`.

    O PATCH do Google mescla objetos aninhados: sem o null, um evento que troca entre dia
    inteiro e horário ficaria com os dois campos (R12-9).
    """
    ajustado = dict(corpo)
    for ponta in ("start", "end"):
        if ponta in corpo:
            oposto = "dateTime" if "date" in corpo[ponta] else "date"
            ajustado[ponta] = {**corpo[ponta], oposto: None}
    return ajustado


class ClienteDaAgenda:
    """Operações sobre a agenda `calendario_id`, com o token desta chamada."""

    def __init__(self, http: ChamadaHttp, token: str, calendario_id: str) -> None:
        self._http = http
        self._token = token
        self._calendario_id = calendario_id

    @property
    def _cabecalhos(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._token}"}

    def listar(self, sync_token: str | None) -> tuple[list[dict[str, Any]], str]:
        """Eventos alterados desde `sync_token` (ou todos, sem token) e o novo syncToken."""
        eventos: list[dict[str, Any]] = []
        pagina: str | None = None
        while True:
            parametros: dict[str, str] = {"showDeleted": "true", "maxResults": "250"}
            if sync_token:
                parametros["syncToken"] = sync_token
            if pagina:
                parametros["pageToken"] = pagina
            url = f"{_url_eventos(self._calendario_id)}?{urllib.parse.urlencode(parametros)}"
            try:
                dados = self._http("GET", url, self._cabecalhos, None)
            except ErroHttpDaAgenda as erro:
                if erro.status == 410:
                    raise SyncTokenExpirada() from None
                raise
            eventos.extend(dados.get("items", []))
            pagina = dados.get("nextPageToken")
            if not pagina:
                return eventos, str(dados.get("nextSyncToken", ""))

    def inserir(self, corpo: dict[str, Any]) -> dict[str, Any]:
        return self._http("POST", _url_eventos(self._calendario_id), self._cabecalhos, corpo)

    def obter(self, evento_id: str) -> dict[str, Any]:
        url = _url_eventos(self._calendario_id, evento_id)
        return self._http("GET", url, self._cabecalhos, None)

    def atualizar(self, evento_id: str, corpo: dict[str, Any]) -> dict[str, Any]:
        url = _url_eventos(self._calendario_id, evento_id)
        return self._http("PATCH", url, self._cabecalhos, _anular_campo_oposto(corpo))

    def apagar(self, evento_id: str) -> None:
        self._http("DELETE", _url_eventos(self._calendario_id, evento_id), self._cabecalhos, None)

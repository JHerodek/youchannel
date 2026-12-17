"""Contrato da sincronização com a agenda (RF-31, F6-1-T06): respostas gravadas, sem rede.

As respostas gravadas seguem a forma dos recursos `events` do Google Agenda (listagem com
`nextSyncToken` e `items`, evento com `etag`, `updated`, `status` e `extendedProperties`).
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from youchannel_engine.db.models import Appointment
from youchannel_engine.scheduler.calendar_sync.api import ClienteDaAgenda
from youchannel_engine.scheduler.calendar_sync.sync import _corpo_compromisso

PASTA = Path(__file__).parent / "google_calendar"
ID_DA_AGENDA = "exemplo1234@group.calendar.google.com"
TOKEN = "ya29.token-de-teste-nao-pode-vazar"


def _gravado(nome: str) -> dict[str, Any]:
    dados: dict[str, Any] = json.loads((PASTA / nome).read_text(encoding="utf-8"))
    return dados


def test_rf31_listagem_gravada_traz_eventos_e_syncToken() -> None:
    gravada = _gravado("listar_eventos.json")
    chamadas: list[tuple[str, str]] = []

    def http(metodo: str, url: str, cabecalhos: dict[str, str], corpo: Any) -> dict[str, Any]:
        chamadas.append((metodo, url))
        assert cabecalhos == {"Authorization": f"Bearer {TOKEN}"}
        copia: dict[str, Any] = json.loads(json.dumps(gravada))
        return copia

    eventos, novo_token = ClienteDaAgenda(http, TOKEN, ID_DA_AGENDA).listar("token-antigo")

    assert novo_token == gravada["nextSyncToken"]
    assert len(eventos) == 3
    assert chamadas[0][0] == "GET"
    assert "syncToken=token-antigo" in chamadas[0][1]
    # O id da agenda tem "@": vai percent-encoded na URL (%40).
    assert "/calendars/exemplo1234%40group.calendar.google.com/events" in chamadas[0][1]


def test_rf31_corpo_enviado_bate_com_o_evento_gravado() -> None:
    gravado = _gravado("evento_gravado.json")
    compromisso = Appointment(
        id=2,
        kind="reuniao",
        title="Reunião com a equipe",
        all_day=False,
        starts_at=datetime(2026, 12, 18, 14, 0, tzinfo=UTC),
        ends_at=datetime(2026, 12, 18, 15, 0, tzinfo=UTC),
        state="ativo",
    )

    corpo = _corpo_compromisso(compromisso)

    assert corpo["summary"] == gravado["summary"]
    assert corpo["start"] == {"dateTime": "2026-12-18T14:00:00+00:00", "timeZone": "UTC"}
    assert corpo["extendedProperties"] == gravado["extendedProperties"]

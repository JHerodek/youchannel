"""Contrato do Google Agenda (RF-31): resposta gravada da criação de agenda, sem rede (RN-08)."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import pytest

from youchannel_engine.publishers.google_calendar import (
    NOME_DA_AGENDA,
    URL_AGENDAS,
    ErroDaAgenda,
    criar_agenda,
    http_json,
)

GRAVADO = Path(__file__).parent / "google_calendar" / "criar_agenda.json"
TOKEN = "ya29.token-de-teste-nao-pode-vazar"


def test_rf31_criar_agenda_envia_nome_e_token_no_formato_gravado() -> None:
    chamadas: list[tuple[str, str, dict[str, str], dict[str, Any] | None]] = []
    resposta_gravada: dict[str, Any] = json.loads(GRAVADO.read_text(encoding="utf-8"))

    def http(
        metodo: str, url: str, cabecalhos: dict[str, str], corpo: dict[str, Any] | None
    ) -> dict[str, Any]:
        chamadas.append((metodo, url, cabecalhos, corpo))
        return dict(resposta_gravada)

    calendario_id = criar_agenda(http, TOKEN)

    assert calendario_id == resposta_gravada["id"]
    metodo, url, cabecalhos, corpo = chamadas[0]
    assert (metodo, url) == ("POST", URL_AGENDAS)
    assert cabecalhos == {"Authorization": f"Bearer {TOKEN}"}
    assert corpo == {"summary": NOME_DA_AGENDA} == {"summary": "YouChannel"}


def test_rf31_resposta_sem_id_vira_erro() -> None:
    with pytest.raises(ErroDaAgenda):
        criar_agenda(lambda *_args: {"summary": "YouChannel"}, TOKEN)


def test_rn08_erro_de_rede_nao_mostra_o_token(monkeypatch: pytest.MonkeyPatch) -> None:
    def sem_rede(*_args: object, **_kwargs: object) -> None:
        raise urllib.error.URLError(f"falhou com {TOKEN}")

    monkeypatch.setattr(urllib.request, "urlopen", sem_rede)
    with pytest.raises(ErroDaAgenda) as erro:
        http_json("POST", URL_AGENDAS, {"Authorization": f"Bearer {TOKEN}"}, {"summary": "x"})
    assert TOKEN not in str(erro.value)

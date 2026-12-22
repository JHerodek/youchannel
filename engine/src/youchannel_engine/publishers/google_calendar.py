"""Google Agenda (RF-31, F6-1-T05a): criação da agenda "YouChannel" com o token da chamada.

O token chega por chamada e não é gravado (RN-08). Erros não levam o token na mensagem.
"""

from __future__ import annotations

import http.client
import json
import urllib.error
from collections.abc import Callable
from typing import Any
from urllib import request as urlrequest

URL_AGENDAS = "https://www.googleapis.com/calendar/v3/calendars"
NOME_DA_AGENDA = "YouChannel"
TIMEOUT_S = 15

# (método, url, cabeçalhos, corpo JSON ou None) -> corpo JSON da resposta.
ChamadaHttp = Callable[[str, str, dict[str, str], dict[str, Any] | None], dict[str, Any]]


class ErroDaAgenda(Exception):
    """Falha ao falar com o Google Agenda. A mensagem nunca traz o token."""


class ErroHttpDaAgenda(ErroDaAgenda):
    """Resposta HTTP de erro do Google Agenda; o código deixa o chamador decidir (404, 410...)."""

    def __init__(self, status: int) -> None:
        super().__init__(f"O Google Agenda respondeu HTTP {status}.")
        self.status = status


def http_json(
    metodo: str, url: str, cabecalhos: dict[str, str], corpo: dict[str, Any] | None
) -> dict[str, Any]:
    dados = None
    cabecalhos = dict(cabecalhos)
    if corpo is not None:
        dados = json.dumps(corpo).encode("utf-8")
        cabecalhos["Content-Type"] = "application/json"
    requisicao = urlrequest.Request(url, data=dados, headers=cabecalhos, method=metodo)
    try:
        with urlrequest.urlopen(requisicao, timeout=TIMEOUT_S) as resposta:
            bruto = resposta.read()
    except urllib.error.HTTPError as erro:
        raise ErroHttpDaAgenda(erro.code) from None
    except (OSError, http.client.HTTPException) as erro:
        # OSError cobre URLError, timeout e reset; HTTPException, resposta cortada (RN-06).
        raise ErroDaAgenda(f"Falha ao falar com o Google Agenda: {type(erro).__name__}") from None
    if not bruto:
        # DELETE responde 204 sem corpo.
        return {}
    try:
        return json.loads(bruto)  # type: ignore[no-any-return]
    except ValueError:
        raise ErroDaAgenda("O Google Agenda devolveu uma resposta inválida.") from None


def criar_agenda(http: ChamadaHttp, token: str) -> str:
    """Cria a agenda "YouChannel" e devolve o ID dela no Google."""
    resposta = http(
        "POST",
        URL_AGENDAS,
        {"Authorization": f"Bearer {token}"},
        {"summary": NOME_DA_AGENDA},
    )
    calendario_id = resposta.get("id")
    if not isinstance(calendario_id, str) or calendario_id == "":
        raise ErroDaAgenda("O Google não devolveu o ID da agenda.")
    return calendario_id


ID_DA_AGENDA_DE_TESTE = "agenda-de-teste@youchannel.local"


def criar_agenda_falsa(token: str) -> str:
    """Modo de teste (e2e): sem rede, sempre a mesma agenda."""
    return ID_DA_AGENDA_DE_TESTE


def criar_agenda_real(token: str) -> str:
    return criar_agenda(http_json, token)

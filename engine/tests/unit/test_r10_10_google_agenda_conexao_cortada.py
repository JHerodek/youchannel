"""R10-10 (RN-06): resposta cortada do Google Agenda é a falha que o ciclo seguinte repete."""

from __future__ import annotations

import socket
import threading
from collections.abc import Iterator

import pytest

from youchannel_engine.publishers.google_calendar import (
    ErroDaAgenda,
    ErroHttpDaAgenda,
    http_json,
)

CORTADO = b"Content-Length: 100\r\nConnection: close\r\n\r\nparcial"
FALHAS = {
    "remote_disconnected": b"",
    "status_invalido": b"lixo\r\n\r\n",
    "corpo_incompleto": b"HTTP/1.1 200 OK\r\n" + CORTADO,
}


def _servidor(resposta: bytes) -> Iterator[str]:
    with socket.create_server(("127.0.0.1", 0)) as escuta:
        escuta.settimeout(10)

        def aceita() -> None:
            conexao, _ = escuta.accept()
            with conexao:
                conexao.recv(65536)
                conexao.sendall(resposta)

        linha = threading.Thread(target=aceita, daemon=True)
        linha.start()
        yield f"http://127.0.0.1:{escuta.getsockname()[1]}/"
        linha.join(timeout=10)


@pytest.fixture(autouse=True)
def _sem_proxy(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    monkeypatch.setenv("no_proxy", "127.0.0.1")


@pytest.mark.parametrize("falha", sorted(FALHAS))
def test_r10_10_resposta_cortada_do_google_agenda_vira_erro_da_agenda(falha: str) -> None:
    for url in _servidor(FALHAS[falha]):
        with pytest.raises(ErroDaAgenda) as erro:
            http_json("GET", url, {}, None)
        assert not isinstance(erro.value, ErroHttpDaAgenda)


def test_r10_10_erro_4xx_do_google_agenda_continua_com_o_status() -> None:
    resposta = b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"
    for url in _servidor(resposta):
        with pytest.raises(ErroHttpDaAgenda) as erro:
            http_json("GET", url, {}, None)
        assert erro.value.status == 404

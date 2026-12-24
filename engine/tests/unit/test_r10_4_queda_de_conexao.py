"""R10-4 (RN-06): queda de conexão no transporte HTTP é falha temporária, não definitiva."""

from __future__ import annotations

import socket
import struct
import threading
from collections.abc import Callable, Iterator

import pytest

from youchannel_engine.jobs.errors import TemporaryJobError
from youchannel_engine.pipeline.metadata.http import post_urllib
from youchannel_engine.publishers.youtube import transporte_urllib

CORTADO = b"Content-Length: 100\r\nConnection: close\r\n\r\nparcial"


def _fecha(conexao: socket.socket) -> None:
    conexao.recv(65536)


def _reset(conexao: socket.socket) -> None:
    conexao.recv(65536)
    # SO_LINGER com tempo zero: o close envia RST em vez de FIN.
    conexao.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))


def _le_pedido(conexao: socket.socket) -> None:
    """Lê cabeçalhos e corpo (Content-Length) antes de responder.

    Fechar o socket com bytes do pedido ainda não lidos faz o Windows mandar RST, e o cliente
    perde a resposta (WinError 10054). No Linux isso passa despercebido.
    """
    pedido = b""
    while b"\r\n\r\n" not in pedido:
        bloco = conexao.recv(65536)
        if not bloco:
            return
        pedido += bloco
    cabecalhos, _, corpo = pedido.partition(b"\r\n\r\n")
    tamanho = 0
    for linha in cabecalhos.split(b"\r\n"):
        if linha.lower().startswith(b"content-length:"):
            tamanho = int(linha.split(b":", 1)[1])
    while len(corpo) < tamanho:
        bloco = conexao.recv(65536)
        if not bloco:
            return
        corpo += bloco


def _responde(dados: bytes) -> Callable[[socket.socket], None]:
    def atende(conexao: socket.socket) -> None:
        _le_pedido(conexao)
        conexao.sendall(dados)

    return atende


FALHAS = {
    "remote_disconnected": _fecha,
    "connection_reset": _reset,
    "status_invalido": _responde(b"lixo\r\n\r\n"),
    "corpo_incompleto": _responde(b"HTTP/1.1 200 OK\r\n" + CORTADO),
    "corpo_de_erro_incompleto": _responde(b"HTTP/1.1 400 Bad Request\r\n" + CORTADO),
}


def _servidor(atende: Callable[[socket.socket], None]) -> Iterator[str]:
    with socket.create_server(("127.0.0.1", 0)) as escuta:
        escuta.settimeout(10)

        def aceita() -> None:
            conexao, _ = escuta.accept()
            with conexao:
                atende(conexao)

        linha = threading.Thread(target=aceita, daemon=True)
        linha.start()
        yield f"http://127.0.0.1:{escuta.getsockname()[1]}/"
        linha.join(timeout=10)


@pytest.fixture(params=sorted(FALHAS))
def url_que_cai(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    yield from _servidor(FALHAS[request.param])


def test_r10_4_queda_no_transporte_das_redes_e_temporaria(url_que_cai: str) -> None:
    with pytest.raises(TemporaryJobError):
        transporte_urllib("GET", url_que_cai, {}, b"", 5.0)


def test_r10_4_queda_no_transporte_do_llm_e_temporaria(url_que_cai: str) -> None:
    with pytest.raises(TemporaryJobError):
        post_urllib(url_que_cai, {}, b"{}", 5.0)


@pytest.mark.parametrize("transporte", ["redes", "llm"])
def test_r10_4_erro_4xx_completo_continua_devolvido(
    transporte: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    resposta = b"HTTP/1.1 400 Bad Request\r\nContent-Length: 4\r\nConnection: close\r\n\r\nerro"
    for url in _servidor(_responde(resposta)):
        if transporte == "redes":
            status, _, corpo = transporte_urllib("GET", url, {}, b"", 5.0)
        else:
            status, _, corpo = post_urllib(url, {}, b"{}", 5.0)
        assert (status, corpo) == (400, b"erro")

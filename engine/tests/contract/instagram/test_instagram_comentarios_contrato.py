"""Contrato da leitura de comentários do Instagram (RF-32, RN-18, F6-2-T02b): respostas gravadas.

Os JSON seguem a forma descrita na documentação oficial (ver `docs/INTEGRACOES.md`), sem rede.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest

from youchannel_engine.comments.instagram import ColetorDeComentariosInstagram
from youchannel_engine.jobs.errors import QuotaExceededError

PASTA = Path(__file__).parent
TOKEN = "IGQV-token-de-teste-nao-pode-vazar"


def _roteador(respostas: dict[str, tuple[int, bytes]], chamadas: list[str]) -> Any:
    def transporte(
        metodo: str, url: str, cabecalhos: dict[str, str], corpo: bytes, timeout: float
    ) -> tuple[int, dict[str, str], bytes]:
        chamadas.append(url)
        assert metodo == "GET" and cabecalhos == {"Authorization": f"Bearer {TOKEN}"}
        for trecho, (status, dados) in respostas.items():
            if trecho in url:
                return status, {}, dados
        raise AssertionError(f"URL sem resposta gravada: {url}")

    return transporte


def test_rf32_lista_so_os_videos_da_conta() -> None:
    chamadas: list[str] = []
    transporte = _roteador(
        {"/ig-user-1/media": (200, (PASTA / "midias.json").read_bytes())}, chamadas
    )

    ids = ColetorDeComentariosInstagram(transporte).videos(TOKEN, "ig-user-1")

    assert ids == ["m1", "m3"]
    assert parse_qs(urlsplit(chamadas[0]).query)["fields"] == ["id,media_type,timestamp"]


def test_rn18_pedido_de_comentarios_nao_pede_dados_do_autor() -> None:
    chamadas: list[str] = []
    transporte = _roteador(
        {"/m1/comments": (200, (PASTA / "comentarios_m1.json").read_bytes())}, chamadas
    )

    pagina = ColetorDeComentariosInstagram(transporte).pagina(TOKEN, "m1")

    campos = parse_qs(urlsplit(chamadas[0]).query)["fields"][0]
    assert "username" not in campos and "from" not in campos and "user" not in campos
    assert "replies" in campos and "like_count" in campos
    assert len(pagina.conversas) == 2
    assert pagina.conversas[0].respostas[0].id_pai == "ig-c1"


def test_rn20_limite_de_chamadas_vira_quota() -> None:
    transporte = _roteador(
        {"/m1/comments": (400, (PASTA / "erro_limite_comentarios.json").read_bytes())}, []
    )

    with pytest.raises(QuotaExceededError):
        ColetorDeComentariosInstagram(transporte).pagina(TOKEN, "m1")

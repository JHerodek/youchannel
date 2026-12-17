"""Contrato da leitura de comentários do YouTube (RF-32, RN-18, RN-20): respostas gravadas.

Os JSON seguem a forma documentada de `commentThreads.list` (ver `README.md` desta pasta).
"""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest

from youchannel_engine.comments.youtube import (
    ColetorDeComentariosYouTube,
    ComentarioColetado,
    ErroDeComentarios,
    interpreta_pagina,
)
from youchannel_engine.jobs.errors import QuotaExceededError, TemporaryJobError

PASTA = Path(__file__).parent
TOKEN = "ya29.token-de-teste-nao-pode-vazar"


def _gravado(nome: str) -> bytes:
    return (PASTA / nome).read_bytes()


def test_rf32_pagina_gravada_vira_conversas_sem_campos_de_autor() -> None:
    pagina = interpreta_pagina(json.loads(_gravado("comentarios_pagina_1.json")))

    assert len(pagina.conversas) == 10
    assert pagina.proxima == "PAGINA2"
    campos = {campo.name for campo in dataclasses.fields(ComentarioColetado)}
    assert not any("author" in c or "autor" in c or "channel" in c for c in campos)


def test_rf32_pedido_usa_os_parametros_da_doc() -> None:
    chamadas: list[str] = []

    def transporte(
        metodo: str, url: str, cabecalhos: dict[str, str], corpo: bytes, timeout: float
    ) -> tuple[int, dict[str, str], bytes]:
        chamadas.append(url)
        assert metodo == "GET" and cabecalhos == {"Authorization": f"Bearer {TOKEN}"}
        return 200, {}, _gravado("comentarios_pagina_1.json")

    ColetorDeComentariosYouTube(transporte).pagina(TOKEN, "UC-canal-de-teste", "PAGINA2")

    consulta = parse_qs(urlsplit(chamadas[0]).query)
    assert urlsplit(chamadas[0]).path == "/youtube/v3/commentThreads"
    assert consulta["allThreadsRelatedToChannelId"] == ["UC-canal-de-teste"]
    assert consulta["order"] == ["time"]
    assert consulta["part"] == ["snippet,replies"]
    assert consulta["pageToken"] == ["PAGINA2"]
    assert "channel==MINE" not in chamadas[0]


def test_rn20_quota_vira_quota_e_nao_falha() -> None:
    def transporte(*_args: Any) -> tuple[int, dict[str, str], bytes]:
        return 403, {}, _gravado("erro_quota_comentarios.json")

    with pytest.raises(QuotaExceededError):
        ColetorDeComentariosYouTube(transporte).pagina(TOKEN, "UC-canal-de-teste")


def test_rf32_comentarios_desligados_viram_recusa_definitiva() -> None:
    def transporte(*_args: Any) -> tuple[int, dict[str, str], bytes]:
        return 403, {}, _gravado("erro_comentarios_desligados.json")

    with pytest.raises(ErroDeComentarios) as erro:
        ColetorDeComentariosYouTube(transporte).pagina(TOKEN, "UC-canal-de-teste")
    assert "commentsDisabled" in str(erro.value)


def test_rn08_erro_de_rede_nao_mostra_o_token() -> None:
    def transporte(*_args: Any) -> tuple[int, dict[str, str], bytes]:
        return 503, {}, b"{}"

    with pytest.raises(TemporaryJobError) as erro:
        ColetorDeComentariosYouTube(transporte).pagina(TOKEN, "UC-canal-de-teste")
    assert TOKEN not in str(erro.value)

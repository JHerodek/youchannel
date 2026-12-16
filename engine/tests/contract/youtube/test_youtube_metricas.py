"""Coleta de métricas do YouTube com respostas gravadas (RF-26). Sem chamada real."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, date, datetime
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

from youchannel_engine.jobs.errors import QuotaExceededError, TemporaryJobError
from youchannel_engine.publishers.youtube import PublisherRejectedError, YouTubePublisher

GRAVADAS = Path(__file__).parent
TOKEN = "ya29.token-de-teste"
VIDEO = "dMH0bHeiRNg"
INICIO = date(2026, 12, 1)
FIM = date(2026, 12, 15)
COLETA = datetime(2026, 12, 16, 9, 0, tzinfo=UTC)

Resposta = tuple[int, Mapping[str, str], bytes]


def _gravada(nome: str) -> bytes:
    return (GRAVADAS / nome).read_bytes()


class TransporteGravado:
    def __init__(self, respostas: list[Resposta]) -> None:
        self._respostas = list(respostas)
        self.pedidos: list[tuple[str, str, dict[str, str]]] = []

    def __call__(
        self, metodo: str, url: str, cabecalhos: dict[str, str], corpo: bytes, timeout: float
    ) -> Resposta:
        self.pedidos.append((metodo, url, dict(cabecalhos)))
        return self._respostas.pop(0)


def _ok(nome: str) -> Resposta:
    return 200, {}, _gravada(nome)


def test_rf26_coleta_metricas() -> None:
    transporte = TransporteGravado([_ok("metricas_ok.json")])

    metricas = YouTubePublisher(transporte).metricas(TOKEN, VIDEO, INICIO, FIM, coletado_em=COLETA)

    assert metricas.valores == {
        "views": 1520.0,
        "likes": 88.0,
        "comments": 12.0,
        "shares": 7.0,
        "averageViewDuration": 94.5,
        "averageViewPercentage": 41.2,
        "estimatedMinutesWatched": 2398.0,
        "subscribersGained": 15.0,
    }
    assert metricas.coletado_em == COLETA.isoformat()
    assert metricas.inicio == "2026-12-01"
    assert metricas.fim == "2026-12-15"
    metodo, url, cabecalhos = transporte.pedidos[0]
    assert metodo == "GET"
    assert cabecalhos["Authorization"] == f"Bearer {TOKEN}"
    consulta = parse_qs(urlsplit(url).query)
    assert urlsplit(url).netloc == "youtubeanalytics.googleapis.com"
    assert consulta["ids"] == ["channel==MINE"]
    assert consulta["filters"] == [f"video=={VIDEO}"]
    assert consulta["startDate"] == ["2026-12-01"]
    assert consulta["endDate"] == ["2026-12-15"]
    assert consulta["metrics"] == [
        "views,likes,comments,shares,averageViewDuration,averageViewPercentage,"
        "estimatedMinutesWatched,subscribersGained"
    ]


def test_rf26_sem_linhas_devolve_valores_vazios() -> None:
    transporte = TransporteGravado([_ok("metricas_sem_dados.json")])

    metricas = YouTubePublisher(transporte).metricas(TOKEN, VIDEO, INICIO, FIM, COLETA)

    assert metricas.valores == {}


def test_rf26_id_invalido_nao_chega_a_rede() -> None:
    transporte = TransporteGravado([])

    with pytest.raises(ValueError):
        YouTubePublisher(transporte).metricas(TOKEN, "../etc", INICIO, FIM, COLETA)
    assert transporte.pedidos == []


def test_rf26_periodo_invertido_nao_chega_a_rede() -> None:
    transporte = TransporteGravado([])

    with pytest.raises(ValueError):
        YouTubePublisher(transporte).metricas(TOKEN, VIDEO, FIM, INICIO, COLETA)
    assert transporte.pedidos == []


def test_rf26_token_recusado_vira_temporario() -> None:
    transporte = TransporteGravado([(401, {}, b"{}")])

    with pytest.raises(TemporaryJobError):
        YouTubePublisher(transporte).metricas(TOKEN, VIDEO, INICIO, FIM, COLETA)


def test_rf26_quota_vira_quota() -> None:
    transporte = TransporteGravado([(403, {}, _gravada("erro_quota.json"))])

    with pytest.raises(QuotaExceededError):
        YouTubePublisher(transporte).metricas(TOKEN, VIDEO, INICIO, FIM, COLETA)


def test_rf26_recusa_definitiva() -> None:
    transporte = TransporteGravado([(400, {}, b'{"error":{"message":"bad"}}')])

    with pytest.raises(PublisherRejectedError):
        YouTubePublisher(transporte).metricas(TOKEN, VIDEO, INICIO, FIM, COLETA)

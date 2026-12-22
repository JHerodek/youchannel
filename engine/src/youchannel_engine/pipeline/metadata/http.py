"""HTTP e erros comuns aos provedores de LLM (RN-06). Chave só em cabeçalho, nunca em log."""

from __future__ import annotations

import http.client
import json
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from datetime import UTC, datetime, timedelta

from youchannel_engine.jobs.errors import QuotaExceededError, TemporaryJobError
from youchannel_engine.pipeline.metadata.types import InvalidLLMOutputError

TIMEOUT_SECONDS = 60.0

# (url, cabeçalhos, corpo, timeout) -> (status, cabeçalhos da resposta, corpo da resposta)
Post = Callable[[str, dict[str, str], bytes, float], tuple[int, Mapping[str, str], bytes]]


class LLMRejectedError(Exception):
    """O LLM recusou a chamada (chave, modelo ou corpo inválidos). Falha definitiva."""


def post_urllib(
    url: str, cabecalhos: dict[str, str], corpo: bytes, timeout: float
) -> tuple[int, Mapping[str, str], bytes]:
    pedido = urllib.request.Request(url, data=corpo, headers=cabecalhos, method="POST")
    try:
        try:
            with urllib.request.urlopen(pedido, timeout=timeout) as resposta:  # noqa: S310 - URL HTTPS fixa
                return resposta.status, dict(resposta.headers), resposta.read()
        except urllib.error.HTTPError as erro:
            return erro.code, dict(erro.headers), erro.read()
    except (OSError, http.client.HTTPException) as erro:
        # OSError cobre URLError, timeout e reset; HTTPException, resposta cortada (RN-06).
        raise TemporaryJobError(f"falha de rede ao falar com o LLM: {erro}") from erro


def verifica_status(status: int, cabecalhos: Mapping[str, str]) -> None:
    """Mapeia o status HTTP para as falhas da RN-06: 429 quota, 5xx temporário, resto definitivo."""
    if status == 200:
        return
    if status == 429:
        raise QuotaExceededError("quota do LLM esgotada", renovacao(cabecalhos))
    if status >= 500:
        raise TemporaryJobError(f"LLM indisponível (HTTP {status})")
    raise LLMRejectedError(f"LLM recusou a chamada (HTTP {status})")


def le_json(dados: bytes) -> object:
    try:
        return json.loads(dados)
    except json.JSONDecodeError as erro:
        raise InvalidLLMOutputError("resposta do LLM não é JSON") from erro


def renovacao(cabecalhos: Mapping[str, str]) -> datetime | None:
    """Usa o cabeçalho retry-after (segundos) quando informado; senão, None (padrão de 1 h)."""
    bruto = {k.lower(): v for k, v in cabecalhos.items()}.get("retry-after", "")
    try:
        segundos = int(bruto)
    except ValueError:
        return None
    return datetime.now(UTC) + timedelta(seconds=max(segundos, 0))

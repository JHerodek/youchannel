"""Erros que os handlers de job levantam para dizer à fila o que fazer (RN-06)."""

from __future__ import annotations

from datetime import datetime


class TemporaryJobError(Exception):
    """Falha temporária (rede, serviço fora do ar): entra na política de retentativas."""


class TokenRecusadoError(TemporaryJobError):
    """A rede recusou o access token (401): o main precisa renová-lo antes da nova tentativa."""


class QuotaExceededError(Exception):
    """Quota da rede esgotada: o job vai a `aguardando_quota` e não conta como tentativa.

    `retry_at` é a renovação da quota informada pela rede (UTC). Se for None, a fila
    usa 1 h, como manda a RN-06.
    """

    def __init__(self, message: str = "quota esgotada", retry_at: datetime | None = None) -> None:
        super().__init__(message)
        self.retry_at = retry_at


class TransicaoInvalidaError(Exception):
    """Ação de fila não permitida no estado atual do job (ex.: cancelar um job em execução)."""

"""Logs locais do motor em `<dados>/logs`, com rotação e sem segredos (RP-05)."""

from __future__ import annotations

import logging
import re
from collections.abc import Sequence
from logging.handlers import RotatingFileHandler
from pathlib import Path

LOGGER_NAME = "youchannel_engine"
LOG_FILENAME = "motor.log"
LOG_MAX_BYTES = 10 * 1024 * 1024
LOG_BACKUP_COUNT = 5
REDACTED = "[REDACTED]"
FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"

# "Bearer <valor>" em cabeçalhos e chaves como token=, secret:, password=, api_key= em texto.
_BEARER = re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._~+/=-]+")
_CHAVE_SECRETA = re.compile(
    r"(?i)([\w-]*(?:token|secret|password|senha|api[_-]?key|chave)[\w-]*[\"']?\s*[=:]\s*[\"']?)"
    r"[^\s\"',;&]+"
)


def redact(text: str, secrets: Sequence[str] = ()) -> str:
    """Troca os segredos conhecidos e os valores de chaves sensíveis por `[REDACTED]`."""
    for secret in secrets:
        if secret:
            text = text.replace(secret, REDACTED)
    text = _BEARER.sub(rf"\1{REDACTED}", text)
    return _CHAVE_SECRETA.sub(rf"\1{REDACTED}", text)


class SecretFilter(logging.Filter):
    """Redige a mensagem e a traceback antes de gravar o registro."""

    def __init__(self, secrets: Sequence[str]) -> None:
        super().__init__()
        self._secrets = tuple(secret for secret in secrets if secret)

    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        if record.exc_info:
            message = f"{message}\n{logging.Formatter().formatException(record.exc_info)}"
        record.msg = redact(message, self._secrets)
        record.args = ()
        record.exc_info = None
        record.exc_text = None
        return True


def configure_logging(
    logs_dir: Path,
    secrets: Sequence[str] = (),
    *,
    max_bytes: int = LOG_MAX_BYTES,
    backup_count: int = LOG_BACKUP_COUNT,
) -> RotatingFileHandler:
    """Liga o logger do motor a `logs_dir/motor.log`. Troca a configuração anterior, se houver."""
    logs_dir.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger(LOGGER_NAME)
    for previous in list(logger.handlers):
        logger.removeHandler(previous)
        previous.close()

    handler = RotatingFileHandler(
        logs_dir / LOG_FILENAME,
        maxBytes=max_bytes,
        backupCount=backup_count,
        encoding="utf-8",
    )
    handler.setFormatter(logging.Formatter(FORMAT))
    handler.addFilter(SecretFilter(secrets))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    return handler

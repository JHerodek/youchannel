"""Configuração do motor, recebida do processo main do Electron na inicialização."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass

HOST = "127.0.0.1"
ENV_PORT = "YOUCHANNEL_PORT"
ENV_SESSION_TOKEN = "YOUCHANNEL_SESSION_TOKEN"


class ConfigError(ValueError):
    """Configuração de inicialização inválida."""


@dataclass(frozen=True, slots=True)
class Settings:
    """Porta e token de sessão. O host é sempre 127.0.0.1 e não é configurável."""

    port: int
    session_token: str

    def __post_init__(self) -> None:
        if not 1 <= self.port <= 65535:
            raise ConfigError(f"{ENV_PORT} must be between 1 and 65535, got {self.port}")
        if not self.session_token:
            raise ConfigError(f"{ENV_SESSION_TOKEN} must not be empty")

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> Settings:
        env = os.environ if environ is None else environ
        raw_port = env.get(ENV_PORT, "")
        try:
            port = int(raw_port)
        except ValueError as exc:
            raise ConfigError(f"{ENV_PORT} must be an integer, got {raw_port!r}") from exc
        return cls(port=port, session_token=env.get(ENV_SESSION_TOKEN, ""))

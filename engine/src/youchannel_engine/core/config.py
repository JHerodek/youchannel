"""Configuração do motor, recebida do processo main do Electron na inicialização."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

HOST = "127.0.0.1"
ENV_PORT = "YOUCHANNEL_PORT"
ENV_SESSION_TOKEN = "YOUCHANNEL_SESSION_TOKEN"
ENV_DATA_DIR = "YOUCHANNEL_DATA_DIR"
ENV_FFPROBE = "YOUCHANNEL_FFPROBE"
ENV_FFMPEG = "YOUCHANNEL_FFMPEG"
# Só para testes: troca o Whisper e o LLM por substitutos locais, sem rede e sem modelo.
ENV_FAKE_PIPELINE = "YOUCHANNEL_FAKE_PIPELINE"
# Só para e2e: liga a etapa de quadros e capa (RF-20) no modo de teste, sem tocar nas Configurações.
ENV_FAKE_THUMBNAILS = "YOUCHANNEL_FAKE_THUMBNAILS"
APP_DIR_NAME = "YouChannel"


class ConfigError(ValueError):
    """Configuração de inicialização inválida."""


def default_data_dir(environ: Mapping[str, str] | None = None) -> Path:
    """Diretório de dados da instalação: `%APPDATA%/YouChannel` no Windows (RP-04, RP-05)."""
    env = os.environ if environ is None else environ
    appdata = env.get("APPDATA", "")
    if appdata:
        return Path(appdata) / APP_DIR_NAME
    # Fora do Windows (desenvolvimento e CI Linux) usa a convenção XDG.
    return Path.home() / ".local" / "share" / APP_DIR_NAME


@dataclass(frozen=True, slots=True)
class Settings:
    """Porta, token de sessão e diretório de dados. O host é sempre 127.0.0.1."""

    port: int
    session_token: str
    data_dir: Path = field(default_factory=default_data_dir)
    # Caminho do ffprobe. No app empacotado, aponta para o binário dentro do instalador.
    ffprobe: str = "ffprobe"
    # Caminho do ffmpeg, usado nas edições (corte de silêncios, RF-18).
    ffmpeg: str = "ffmpeg"
    # Modo de teste (e2e): transcrição e LLM falsos. Nunca ligado no app empacotado.
    fake_pipeline: bool = False
    # Modo de teste (e2e): liga `thumbnails_enabled` e enfileira os quadros depois dos metadados.
    fake_thumbnails: bool = False

    def __post_init__(self) -> None:
        if not 1 <= self.port <= 65535:
            raise ConfigError(f"{ENV_PORT} must be between 1 and 65535, got {self.port}")
        if not self.session_token:
            raise ConfigError(f"{ENV_SESSION_TOKEN} must not be empty")
        if not self.data_dir.is_absolute():
            raise ConfigError(f"{ENV_DATA_DIR} must be an absolute path, got {self.data_dir}")

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> Settings:
        env = os.environ if environ is None else environ
        raw_port = env.get(ENV_PORT, "")
        try:
            port = int(raw_port)
        except ValueError as exc:
            raise ConfigError(f"{ENV_PORT} must be an integer, got {raw_port!r}") from exc
        raw_dir = env.get(ENV_DATA_DIR, "")
        data_dir = Path(raw_dir) if raw_dir else default_data_dir(env)
        ffprobe = env.get(ENV_FFPROBE, "") or "ffprobe"
        ffmpeg = env.get(ENV_FFMPEG, "") or "ffmpeg"
        return cls(
            port=port,
            session_token=env.get(ENV_SESSION_TOKEN, ""),
            data_dir=data_dir,
            ffprobe=ffprobe,
            ffmpeg=ffmpeg,
            fake_pipeline=env.get(ENV_FAKE_PIPELINE, "") == "1",
            fake_thumbnails=env.get(ENV_FAKE_THUMBNAILS, "") == "1",
        )

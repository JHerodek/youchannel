from __future__ import annotations

import pytest

from youchannel_engine.core.config import ConfigError, Settings
from youchannel_engine.main import run


def test_rnf06_config_le_porta_e_token_do_ambiente() -> None:
    settings = Settings.from_env({"YOUCHANNEL_PORT": "8765", "YOUCHANNEL_SESSION_TOKEN": "abc"})

    assert settings == Settings(port=8765, session_token="abc")


@pytest.mark.parametrize("porta", ["", "abc", "0", "65536"])
def test_rnf06_config_rejeita_porta_invalida(porta: str) -> None:
    with pytest.raises(ConfigError):
        Settings.from_env({"YOUCHANNEL_PORT": porta, "YOUCHANNEL_SESSION_TOKEN": "abc"})


def test_rnf06_config_exige_token() -> None:
    with pytest.raises(ConfigError):
        Settings.from_env({"YOUCHANNEL_PORT": "8765"})


def test_rnf06_bind_somente_loopback(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, object] = {}

    def fake_run(app: object, **kwargs: object) -> None:
        captured.update(kwargs)

    monkeypatch.setenv("YOUCHANNEL_PORT", "8765")
    monkeypatch.setenv("YOUCHANNEL_SESSION_TOKEN", "abc")
    monkeypatch.setattr("youchannel_engine.main.uvicorn.run", fake_run)

    run()

    assert captured["host"] == "127.0.0.1"
    assert captured["port"] == 8765

from __future__ import annotations

from pathlib import Path

import pytest
import uvicorn

from youchannel_engine.core.config import ConfigError, Settings, default_data_dir
from youchannel_engine.main import run


def test_rnf06_config_le_porta_e_token_do_ambiente() -> None:
    settings = Settings.from_env(
        {
            "YOUCHANNEL_PORT": "8765",
            "YOUCHANNEL_SESSION_TOKEN": "abc",
            "YOUCHANNEL_DATA_DIR": str(Path.cwd()),
        }
    )

    assert settings == Settings(port=8765, session_token="abc", data_dir=Path.cwd())


def test_rp04_config_le_diretorio_de_dados_do_ambiente() -> None:
    pasta = Path.cwd() / "dados"

    settings = Settings.from_env(
        {
            "YOUCHANNEL_PORT": "8765",
            "YOUCHANNEL_SESSION_TOKEN": "abc",
            "YOUCHANNEL_DATA_DIR": str(pasta),
        }
    )

    assert settings.data_dir == pasta


def test_rp04_diretorio_padrao_fica_em_appdata() -> None:
    assert default_data_dir({"APPDATA": "/appdata"}) == Path("/appdata") / "YouChannel"


def test_rp04_config_rejeita_diretorio_de_dados_relativo() -> None:
    with pytest.raises(ConfigError):
        Settings.from_env(
            {
                "YOUCHANNEL_PORT": "8765",
                "YOUCHANNEL_SESSION_TOKEN": "abc",
                "YOUCHANNEL_DATA_DIR": "dados",
            }
        )


@pytest.fixture(autouse=True)
def _sem_taskkill(monkeypatch: pytest.MonkeyPatch) -> None:
    # run() encerra a árvore de processos ao sair. No Windows isso é `taskkill /T /F` sobre o
    # PID atual: mataria o próprio pytest (run do CI, job "Instalador (Windows)", #366).
    monkeypatch.setattr("youchannel_engine.main.encerrar_arvore_de_processos", lambda pid: None)


@pytest.mark.parametrize("porta", ["", "abc", "0", "65536"])
def test_rnf06_config_rejeita_porta_invalida(porta: str) -> None:
    with pytest.raises(ConfigError):
        Settings.from_env({"YOUCHANNEL_PORT": porta, "YOUCHANNEL_SESSION_TOKEN": "abc"})


def test_rnf06_config_exige_token() -> None:
    with pytest.raises(ConfigError):
        Settings.from_env({"YOUCHANNEL_PORT": "8765"})


def test_rnf06_bind_somente_loopback(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    captured: dict[str, object] = {}

    class FakeServer:
        def __init__(self, config: uvicorn.Config) -> None:
            captured["host"] = config.host
            captured["port"] = config.port

        def run(self) -> None:
            return None

    monkeypatch.setenv("YOUCHANNEL_PORT", "8765")
    monkeypatch.setenv("YOUCHANNEL_SESSION_TOKEN", "abc")
    monkeypatch.setenv("YOUCHANNEL_DATA_DIR", str(tmp_path))
    monkeypatch.setattr("youchannel_engine.main.uvicorn.Server", FakeServer)

    run()

    assert captured["host"] == "127.0.0.1"
    assert captured["port"] == 8765


def test_rp04_run_migra_o_banco_antes_de_subir(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    ordem: list[str] = []

    monkeypatch.setenv("YOUCHANNEL_PORT", "8765")
    monkeypatch.setenv("YOUCHANNEL_SESSION_TOKEN", "abc")
    monkeypatch.setenv("YOUCHANNEL_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(
        "youchannel_engine.main.migrate_database",
        lambda data_dir: ordem.append(f"migra:{data_dir}"),
    )

    class FakeServer:
        def __init__(self, config: uvicorn.Config) -> None:
            pass

        def run(self) -> None:
            ordem.append("sobe")

    monkeypatch.setattr("youchannel_engine.main.uvicorn.Server", FakeServer)

    run()

    assert ordem == [f"migra:{tmp_path}", "sobe"]

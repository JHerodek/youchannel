"""FC4-T09: FFmpeg e ffprobe leem a saída em UTF-8 (no Windows o padrão seria cp1252)."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest

from youchannel_engine.pipeline.edit.reframe import le_cabecalho
from youchannel_engine.pipeline.edit.silence import detectar_silencios
from youchannel_engine.pipeline.importer.probe import probe_media
from youchannel_engine.pipeline.thumbnails.capa import extrai_quadro, gera_capa


@pytest.fixture
def chamadas(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    registradas: list[dict[str, Any]] = []

    def falso(args: Any, **kwargs: Any) -> subprocess.CompletedProcess[str]:
        registradas.append(kwargs)
        return subprocess.CompletedProcess(args, 0, stdout="{}", stderr="")

    monkeypatch.setattr(subprocess, "run", falso)
    return registradas


def _ignora(chamada: Any) -> None:
    try:
        chamada()
    except Exception:  # noqa: BLE001 - só interessam os argumentos do subprocesso
        pass


def test_fc4_t09_ffmpeg_e_ffprobe_leem_saida_em_utf8(
    chamadas: list[dict[str, Any]], tmp_path: Path
) -> None:
    video = tmp_path / "CAPÍTULO 1.mp4"
    _ignora(lambda: probe_media(video))
    _ignora(lambda: detectar_silencios(video, -30.0, 0.5))
    _ignora(lambda: le_cabecalho(video))
    _ignora(lambda: extrai_quadro(video, 1.0, tmp_path / "q.png"))
    _ignora(lambda: gera_capa(tmp_path / "q.png", "Título", tmp_path / "c.png"))
    assert len(chamadas) >= 5
    for kwargs in chamadas:
        assert kwargs.get("encoding") == "utf-8"
        assert kwargs.get("errors") == "replace"

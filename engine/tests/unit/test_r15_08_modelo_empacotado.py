"""R15-08: o motor empacotado leva o MediaPipe nativo e o modelo de rosto (RF-19)."""

from __future__ import annotations

import runpy
import sys
from pathlib import Path
from typing import Any

import pytest

from youchannel_engine.pipeline.edit import reframe

ENGINE = Path(__file__).resolve().parents[2]
NOME = "blaze_face_short_range.tflite"
DESTINO = Path("youchannel_engine", "pipeline", "edit", "modelos")


def test_r15_08_modelo_no_codigo_fonte(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delattr(sys, "frozen", raising=False)
    caminho = reframe.caminho_do_modelo()
    assert caminho == ENGINE / "src" / DESTINO / NOME
    assert caminho.is_file()


def test_r15_08_modelo_no_motor_congelado(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    assert reframe.caminho_do_modelo() == tmp_path / DESTINO / NOME


def test_r15_08_spec_leva_o_modelo_e_o_mediapipe_nativo(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    analise: dict[str, Any] = {}

    class Falso:
        pure = scripts = binaries = datas = None

        def __init__(self, *_args: object, **_kwargs: object) -> None:
            pass

    class Analise(Falso):
        def __init__(self, *_args: object, **kwargs: Any) -> None:
            analise.update(kwargs)

    monkeypatch.chdir(ENGINE)
    runpy.run_path(
        str(ENGINE / "youchannel_engine.spec"),
        init_globals={"Analysis": Analise, "PYZ": Falso, "EXE": Falso, "COLLECT": Falso},
    )

    modelos = [destino for origem, destino in analise["datas"] if Path(origem).name == NOME]
    assert [Path(destino) for destino in modelos] == [DESTINO]
    assert "mediapipe.tasks.c" in analise["hiddenimports"]
    nativos = [
        Path(destino)
        for origem, destino in analise["binaries"]
        if Path(origem).name.startswith("libmediapipe")
    ]
    assert Path("mediapipe", "tasks", "c") in nativos

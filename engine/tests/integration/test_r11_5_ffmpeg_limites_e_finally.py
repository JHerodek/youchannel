"""R11-5: limite proporcional no reenquadramento e nas legendas, ffprobe e amostragem limitados."""

from __future__ import annotations

import subprocess
import sys
import types
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy.orm import Session

from youchannel_engine.db.models import Base, Item
from youchannel_engine.db.session import create_sqlite_engine
from youchannel_engine.jobs.queue import JobQueue
from youchannel_engine.jobs.worker import Worker
from youchannel_engine.pipeline.edit import captions, reframe, silence
from youchannel_engine.pipeline.edit.handler_legendas import criar_handler_legendar

TRES_HORAS_S = 3 * 3600.0


def _reenquadra(pasta: Path) -> None:
    reframe.reenquadrar(pasta / "bruto.mp4", pasta / "saida.mp4")


def _legenda(pasta: Path) -> None:
    captions.queima_legendas(pasta / "bruto.mp4", [], pasta / "saida.mp4", duracao_s=TRES_HORAS_S)


@pytest.mark.parametrize("etapa", [_reenquadra, _legenda])
def test_r11_5a_video_longo_usa_limite_proporcional_a_duracao(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, etapa: Callable[[Path], None]
) -> None:
    monkeypatch.setattr(
        reframe, "le_cabecalho", lambda *_: reframe.Cabecalho(TRES_HORAS_S, 640, 360, True)
    )
    monkeypatch.setattr(reframe, "_amostra_rostos", lambda *_: [(0.0, 0.5)])
    limites: list[float] = []

    def falso(comando: list[str], **opcoes: Any) -> Any:
        if "-vf" in comando:
            limites.append(opcoes["timeout"])
            (Path(opcoes.get("cwd") or ".") / comando[-1]).write_bytes(b"video")
        return subprocess.CompletedProcess(comando, 0, "", "Duration: 03:00:00.00\n")

    monkeypatch.setattr(subprocess, "run", falso)

    etapa(tmp_path)

    assert limites == [silence.limite_do_corte(TRES_HORAS_S)]


def _espia_limite(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    limites: list[float] = []

    def falso(comando: list[str], **opcoes: Any) -> Any:
        limites.append(opcoes["timeout"])
        (Path(opcoes["cwd"]) / comando[-1]).write_bytes(b"video")
        return subprocess.CompletedProcess(comando, 0, "", "")

    monkeypatch.setattr(subprocess, "run", falso)
    return limites


@pytest.mark.parametrize(("duracao_ms", "esperada_s"), [(10_800_000, TRES_HORAS_S), (None, 7200.0)])
def test_r11_5a_handler_de_legendas_usa_a_duracao_do_item_ou_o_fim_da_fala(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    duracao_ms: int | None,
    esperada_s: float,
) -> None:
    engine = create_sqlite_engine(tmp_path / "banco.db")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        item = Item(source_path="bruto.mp4", file_hash="h", state="x", duration_ms=duracao_ms)
        session.add(item)
        session.commit()
        item_id = item.id
    modulo = "youchannel_engine.pipeline.edit.handler_legendas"
    fala = [{"start": 7199.0, "end": 7200.0, "text": "fim"}]
    monkeypatch.setattr(f"{modulo}.etapa_ativa", lambda *_: True)
    monkeypatch.setattr(f"{modulo}.segmentos_da_edicao", lambda *_: fala)
    monkeypatch.setattr(f"{modulo}.video_de_entrada", lambda *_: tmp_path / "bruto.mp4")
    limites = _espia_limite(monkeypatch)
    fila = JobQueue(engine)
    fila.enqueue(item_id, "legendar")
    handler = criar_handler_legendar(engine, tmp_path / "derivados")

    assert Worker(fila, {"legendar": handler}).process_next()

    assert limites == [silence.limite_do_corte(esperada_s)]
    engine.dispose()


def test_r11_5b_ffprobe_lento_vira_erro_de_tempo_limite(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def lento(comando: list[str], **opcoes: Any) -> Any:
        raise subprocess.TimeoutExpired(comando, opcoes["timeout"])

    monkeypatch.setattr(subprocess, "run", lento)

    with pytest.raises(silence.SilenceError, match="tempo limite ao ler a rotação"):
        reframe._le_rotacao(tmp_path / "bruto.mp4", "ffmpeg")


class _Detector:
    """Detector falso do MediaPipe: falha no primeiro quadro."""

    def __enter__(self) -> _Detector:
        return self

    def __exit__(self, *_: object) -> None:
        return None

    def detect(self, _: object) -> None:
        raise RuntimeError("detector quebrou")


def _mediapipe_falso(monkeypatch: pytest.MonkeyPatch) -> None:
    mp = types.ModuleType("mediapipe")
    tasks = types.ModuleType("mediapipe.tasks")
    python = types.ModuleType("mediapipe.tasks.python")
    vision = types.ModuleType("mediapipe.tasks.python.vision")
    mp.__dict__.update(
        tasks=tasks,
        Image=lambda **_: object(),
        ImageFormat=types.SimpleNamespace(SRGB=1),
    )
    tasks.__dict__["python"] = python
    python.__dict__.update(vision=vision, BaseOptions=lambda **_: object())
    vision.__dict__.update(
        FaceDetectorOptions=lambda **_: object(),
        FaceDetector=types.SimpleNamespace(create_from_options=lambda _: _Detector()),
    )
    for modulo in (mp, tasks, python, vision):
        monkeypatch.setitem(sys.modules, modulo.__name__, modulo)


def _ffmpeg_simulado(
    monkeypatch: pytest.MonkeyPatch, programa: str
) -> list[subprocess.Popen[bytes]]:
    """Troca o FFmpeg da amostragem por um processo Python e guarda o processo criado."""
    processos: list[subprocess.Popen[bytes]] = []
    original = subprocess.Popen

    def abre(_: list[str], **opcoes: Any) -> subprocess.Popen[bytes]:
        processo = original([sys.executable, "-c", programa], **opcoes)
        processos.append(processo)
        return processo

    monkeypatch.setattr(subprocess, "Popen", abre)
    return processos


def _amostra(pasta: Path) -> None:
    cabecalho = reframe.Cabecalho(10.0, 640, 360, False)
    reframe._amostra_rostos(pasta / "bruto.mp4", "ffmpeg", 1.0, cabecalho)


def test_r11_5c_excecao_no_detector_mata_o_ffmpeg(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _mediapipe_falso(monkeypatch)
    # Um quadro inteiro (480x270 RGB) e o processo continua vivo, como um FFmpeg no meio do vídeo.
    processos = _ffmpeg_simulado(
        monkeypatch,
        "import sys, time; sys.stdout.buffer.write(bytes(480 * 270 * 3));"
        "sys.stdout.flush(); time.sleep(30)",
    )

    try:
        with pytest.raises(RuntimeError, match="detector quebrou"):
            _amostra(tmp_path)

        assert processos[0].poll() is not None
    finally:
        processos[0].kill()


def test_r11_5c_ffmpeg_sem_saida_e_morto_no_tempo_limite(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _mediapipe_falso(monkeypatch)
    for modulo, nome, valor in (
        (silence, "CUT_TIMEOUT_BASE_S", 0.3),
        (silence, "CUT_TIMEOUT_S_POR_MINUTO", 0.0),
        (reframe, "DETECCAO_TIMEOUT_S", 0.3),
    ):
        monkeypatch.setattr(modulo, nome, valor)
    processos = _ffmpeg_simulado(monkeypatch, "import time; time.sleep(8)")

    with pytest.raises(silence.SilenceError, match="tempo limite ao amostrar"):
        _amostra(tmp_path)

    assert processos[0].poll() is not None

"""R16-08: modelo do Whisper incompleto e volta para a CPU sem as bibliotecas do CUDA.

O Whisper real não roda: `faster_whisper.WhisperModel` é trocado por um falso (testing.md).
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import faster_whisper
import pytest

from youchannel_engine.pipeline.transcribe.modelo import criar_handler_baixar_modelo
from youchannel_engine.pipeline.transcribe.types import ModelNotAvailableError
from youchannel_engine.pipeline.transcribe.whisper import make_whisper_transcriber, model_dir

ARQUIVOS = ("model.bin", "config.json", "tokenizer.json", "vocabulary.txt")
ERRO_CUDA = "Library cublas64_12.dll is not found or cannot be loaded"


def _modelo_no_disco(models_dir: Path, nome: str = "small") -> Path:
    pasta = model_dir(models_dir, nome)
    pasta.mkdir(parents=True)
    for arquivo in ARQUIVOS:
        (pasta / arquivo).write_bytes(b"x")
    return pasta


def _segmentos(erro: str | None) -> Iterator[Any]:
    yield SimpleNamespace(start=0.0, end=0.5, text=" oi ", words=[])
    if erro:
        raise RuntimeError(erro)


def _whisper_falso(
    monkeypatch: pytest.MonkeyPatch,
    na_carga: str | None = None,
    na_iteracao: str | None = None,
) -> list[str]:
    """Troca o WhisperModel; os erros só acontecem fora da CPU. Devolve os devices usados."""
    devices: list[str] = []

    class ModeloFalso:
        def __init__(self, path: str, *, device: str, **kwargs: Any) -> None:
            assert kwargs == {"compute_type": "int8", "local_files_only": True}
            devices.append(device)
            self.device = device
            if na_carga and device != "cpu":
                raise RuntimeError(na_carga)

        def transcribe(self, caminho: str, **kwargs: Any) -> Any:
            erro = na_iteracao if self.device != "cpu" else None
            return _segmentos(erro), SimpleNamespace(language="pt")

    monkeypatch.setattr(faster_whisper, "WhisperModel", ModeloFalso)
    return devices


@pytest.mark.parametrize("arquivo", ARQUIVOS)
@pytest.mark.parametrize("vazio", [False, True])
def test_r16_08_rf03_modelo_incompleto_pede_o_download(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, arquivo: str, vazio: bool
) -> None:
    devices = _whisper_falso(monkeypatch)
    alvo = _modelo_no_disco(tmp_path) / arquivo
    if vazio:
        alvo.write_bytes(b"")
    else:
        alvo.unlink()

    with pytest.raises(ModelNotAvailableError, match="Baixe-o nas Configurações"):
        make_whisper_transcriber(tmp_path)(Path("v.mp4"), None)

    assert devices == []


def test_r16_08_rf03_large_v3_exige_o_preprocessador(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _whisper_falso(monkeypatch)
    _modelo_no_disco(tmp_path, "large-v3")

    with pytest.raises(ModelNotAvailableError):
        make_whisper_transcriber(tmp_path, "large-v3")(Path("v.mp4"), None)


@pytest.mark.parametrize(
    ("na_carga", "na_iteracao"),
    [(ERRO_CUDA, None), (None, ERRO_CUDA), ("CUDA failed with error unknown error", None)],
)
def test_r16_08_rnf01_sem_cuda_transcreve_na_cpu(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    na_carga: str | None,
    na_iteracao: str | None,
) -> None:
    devices = _whisper_falso(monkeypatch, na_carga, na_iteracao)
    _modelo_no_disco(tmp_path)
    transcribe = make_whisper_transcriber(tmp_path)

    resultado = transcribe(Path("v.mp4"), None)
    transcribe(Path("v.mp4"), None)

    assert [s.text for s in resultado.segments] == ["oi"]  # sem repetir o que veio antes do erro
    assert devices == ["auto", "cpu"]  # o modelo da CPU fica em uso
    assert "falling back to CPU" in caplog.text


def test_r16_08_outro_erro_nao_cai_para_cpu(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    devices = _whisper_falso(monkeypatch, na_iteracao="mkl_malloc: failed to allocate memory")
    _modelo_no_disco(tmp_path)

    with pytest.raises(RuntimeError, match="mkl_malloc"):
        make_whisper_transcriber(tmp_path)(Path("v.mp4"), None)

    assert devices == ["auto"]


def _baixa(tmp_path: Path, baixar: Any) -> None:
    ctx: Any = SimpleNamespace(
        payload={"model": "small"},
        report_progress=lambda _p: None,
        set_result=lambda _r: None,
    )
    criar_handler_baixar_modelo(tmp_path, baixar)(ctx)


def test_r16_08_rf22_download_interrompido_nao_deixa_pasta_final(tmp_path: Path) -> None:
    def interrompido(_nome: str, destino: Path) -> None:
        destino.mkdir(parents=True, exist_ok=True)
        (destino / "config.json").write_bytes(b"x")
        raise ConnectionError("rede caiu")

    with pytest.raises(ConnectionError):
        _baixa(tmp_path, interrompido)

    assert not model_dir(tmp_path, "small").exists()


def test_r16_08_rf22_novo_download_completa_a_pasta_incompleta(tmp_path: Path) -> None:
    final = model_dir(tmp_path, "small")
    final.mkdir(parents=True)
    (final / "config.json").write_bytes(b"ja baixado")

    def completo(_nome: str, destino: Path) -> None:
        assert destino != final
        assert (destino / "config.json").read_bytes() == b"ja baixado"  # reaproveita
        for arquivo in ARQUIVOS[:1] + ARQUIVOS[2:]:
            (destino / arquivo).write_bytes(b"x")

    _baixa(tmp_path, completo)

    assert sorted(p.name for p in final.iterdir()) == sorted(ARQUIVOS)
    assert list(tmp_path.iterdir()) == [final]

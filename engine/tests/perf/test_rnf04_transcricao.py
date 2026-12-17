"""Medição do RNF-04 (F2-2-T03): faster-whisper `small` em CPU, até 1× a duração do áudio.

Teste lento: fica fora do `make test`. Só roda no workflow `medicao.yml` (runner Windows), que
define as variáveis abaixo. Sem elas, o teste é pulado. A meta é checada no segundo passe,
com o modelo já carregado (regime de uso, quando o motor fica de pé); o primeiro passe, que
inclui o carregamento, fica registrado no resultado.
"""

from __future__ import annotations

import json
import os
import time
import wave
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from youchannel_engine.pipeline.transcribe.whisper import make_whisper_transcriber


def _fabrica_com_compute_type(compute_type: str) -> Callable[[str], object]:
    from faster_whisper import WhisperModel

    def fabrica(caminho: str) -> object:
        return WhisperModel(caminho, device="cpu", compute_type=compute_type, local_files_only=True)

    return fabrica


META_RNF04 = 1.0  # tempo de transcrição / duração do vídeo


def _duracao_do_wav(caminho: Path) -> float:
    with wave.open(str(caminho)) as wav:
        return float(wav.getnframes()) / float(wav.getframerate())


@pytest.mark.slow
def test_rnf04_transcricao_small_ate_uma_vez_a_duracao() -> None:
    fala = os.environ.get("YOUCHANNEL_FALA_WAV")
    modelos = os.environ.get("YOUCHANNEL_MODELOS_DIR")
    if not fala or not modelos:
        pytest.skip("medição do RNF-04 roda só no workflow medicao.yml")

    caminho = Path(fala)
    duracao = _duracao_do_wav(caminho)
    compute_type = os.environ.get("YOUCHANNEL_COMPUTE_TYPE", "default")
    if compute_type == "default":
        transcrever = make_whisper_transcriber(Path(modelos), "small")
    else:
        transcrever = make_whisper_transcriber(
            Path(modelos), "small", model_factory=_fabrica_com_compute_type(compute_type)
        )

    inicio = time.perf_counter()
    transcrever(caminho, None)  # inclui o carregamento do modelo
    primeiro_passe = time.perf_counter() - inicio

    inicio = time.perf_counter()
    segundo = transcrever(caminho, None)  # regime de uso, modelo já carregado
    segundo_passe = time.perf_counter() - inicio

    palavras = sum(len(seg.words) for seg in segundo.segments)
    registro: dict[str, Any] = {
        "modelo": "small",
        "dispositivo": "cpu (sem GPU no runner)",
        "compute_type": compute_type,
        "duracao_s": round(duracao, 2),
        "primeiro_passe_s": round(primeiro_passe, 2),
        "primeiro_passe_fator": round(primeiro_passe / duracao, 3),
        "segundo_passe_s": round(segundo_passe, 2),
        "segundo_passe_fator": round(segundo_passe / duracao, 3),
        "segmentos": len(segundo.segments),
        "palavras": palavras,
        "idioma_detectado": segundo.language,
        "meta": META_RNF04,
    }
    saida = os.environ.get("YOUCHANNEL_RESULTADO_JSON")
    if saida:
        Path(saida).write_text(json.dumps(registro, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(registro, indent=2, ensure_ascii=False))

    assert palavras > 0, "a transcrição não devolveu palavras: a medição não vale"
    fator = segundo_passe / duracao
    assert fator <= META_RNF04, f"RNF-04 falhou: {fator:.3f}× a duração (meta ≤ {META_RNF04}×)"

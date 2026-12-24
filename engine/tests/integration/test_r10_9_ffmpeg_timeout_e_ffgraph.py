"""R10-9: tempo esgotado do FFmpeg vira retentativa; `.ffgraph` órfão some na subida."""

from __future__ import annotations

import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import Base, Item, Job
from youchannel_engine.db.session import create_sqlite_engine
from youchannel_engine.jobs.queue import JobQueue, JobState
from youchannel_engine.jobs.worker import Worker
from youchannel_engine.main import create_app
from youchannel_engine.pipeline.edit import captions, reframe, silence
from youchannel_engine.pipeline.edit.handler import criar_handler_cortar_silencios
from youchannel_engine.pipeline.thumbnails import capa

falso = pytest.mark.skipif(sys.platform == "win32", reason="o FFmpeg falso é um script sh")


def _ffmpeg_falso(pasta: Path, duracao: str = "00:00:10.00", dorme_em: str = "") -> str:
    """Informa o cabeçalho e um silêncio; dorme na chamada que tiver o argumento `dorme_em`."""
    script = pasta / "ffmpeg-falso"
    script.write_text(
        "#!/bin/sh\n"
        f'case "$*" in *"{dorme_em}"*) exec sleep 30;; esac\n'
        'case "$*" in\n'
        "  *silencedetect*) printf 'silence_start: 2\\nsilence_end: 4\\n' >&2;;\n"
        "  *filter_complex*) ;;\n"
        f"  *) printf 'Duration: {duracao}\\nStream #0:0: Video: h264, 640x360\\n"
        "Stream #0:1: Audio: aac\\n' >&2;;\n"
        "esac\n"
    )
    script.chmod(0o755)
    return str(script)


def _encurta_limites(monkeypatch: pytest.MonkeyPatch) -> None:
    for modulo, nome, valor in (
        (silence, "DETECT_TIMEOUT_S", 0.3),
        (silence, "CUT_TIMEOUT_S", 0.3),
        (silence, "CUT_TIMEOUT_BASE_S", 0.3),
        (silence, "CUT_TIMEOUT_S_POR_MINUTO", 0.0),
        (reframe, "DETECCAO_TIMEOUT_S", 0.3),
        (reframe, "REFRAME_TIMEOUT_S", 0.3),
        (captions, "CAPTIONS_TIMEOUT_S", 0.3),
        (capa, "QUADRO_TIMEOUT_S", 0.3),
    ):
        monkeypatch.setattr(modulo, nome, valor, raising=False)


def _roda_corte(tmp_path: Path, ffmpeg: str) -> Job:
    engine = create_sqlite_engine(tmp_path / "banco.db")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        item = Item(source_path=str(tmp_path / "bruto.mp4"), file_hash="h", state="transcrito")
        session.add(item)
        session.commit()
        item_id = item.id
    fila = JobQueue(engine)
    job_id = fila.enqueue(item_id, "cortar_silencios")
    tipos = {
        "cortar_silencios": criar_handler_cortar_silencios(engine, tmp_path / "derivados", ffmpeg)
    }
    assert Worker(fila, tipos).process_next()
    with Session(engine) as session:
        job = session.get(Job, job_id)
        assert job is not None
        session.expunge(job)
    engine.dispose()
    return job


@falso
@pytest.mark.parametrize("dorme_em", ["silencedetect", "filter_complex"])
def test_r10_9_tempo_esgotado_do_ffmpeg_vira_retentativa(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, dorme_em: str
) -> None:
    monkeypatch.setattr("youchannel_engine.pipeline.edit.handler.etapa_ativa", lambda *_: True)
    _encurta_limites(monkeypatch)

    job = _roda_corte(tmp_path, _ffmpeg_falso(tmp_path, dorme_em=dorme_em))

    assert job.attempts == 1
    assert job.state == JobState.NA_FILA
    assert "tempo limite" in (job.error or "")
    assert "TimeoutExpired" not in (job.error or "")
    pasta = tmp_path / "derivados"
    assert not pasta.exists() or list(pasta.iterdir()) == []


ETAPAS: dict[str, Callable[[Path, str], object]] = {
    "reenquadrar": lambda p, f: reframe.le_cabecalho(p / "bruto.mp4", f),
    "legendar": lambda p, f: captions.queima_legendas(p / "bruto.mp4", [], p / "saida.mp4", f),
    "extrair_quadro": lambda p, f: capa.extrai_quadro(p / "bruto.mp4", 1.0, p / "q.jpg", f),
}


@falso
@pytest.mark.parametrize("etapa", ETAPAS)
def test_r10_9_tempo_esgotado_nas_outras_etapas_e_erro_retentavel(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, etapa: str
) -> None:
    _encurta_limites(monkeypatch)

    with pytest.raises(silence.SilenceError, match="tempo limite"):
        ETAPAS[etapa](tmp_path, _ffmpeg_falso(tmp_path))


@falso
def test_r10_9_limite_do_corte_cresce_com_a_duracao_do_video(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("youchannel_engine.pipeline.edit.handler.etapa_ativa", lambda *_: True)
    limites: list[float] = []
    original = subprocess.run

    def espiao(comando: list[str], **opcoes: Any) -> Any:
        if any(argumento.startswith("-filter_complex") for argumento in comando):
            limites.append(opcoes["timeout"])
        return original(comando, **opcoes)

    monkeypatch.setattr(subprocess, "run", espiao)

    for nome, duracao in (("curto", "00:01:00.00"), ("longo", "03:00:00.00")):
        pasta = tmp_path / nome
        pasta.mkdir()
        _roda_corte(pasta, _ffmpeg_falso(pasta, duracao, dorme_em="nunca"))

    curto, longo = limites
    assert curto >= 1800
    assert longo - curto >= 179 * 60  # ao menos 1 min de margem por minuto de mídia


def test_r10_9_subida_apaga_ffgraph_orfao(tmp_path: Path) -> None:
    dados = tmp_path / "dados"
    migrate_database(dados)
    pasta = dados / "derivados"
    pasta.mkdir()
    (pasta / "tmpab12cd.ffgraph").touch()
    (pasta / "item-1-sem-silencios.mp4").touch()
    # Uma pasta com o nome do padrão faz o `unlink` falhar: a subida segue.
    (pasta / "preso.ffgraph").mkdir()

    with TestClient(create_app(Settings(port=8765, session_token="t" * 32, data_dir=dados))):
        nomes = sorted(arquivo.name for arquivo in pasta.iterdir())

    assert nomes == ["item-1-sem-silencios.mp4", "preso.ffgraph"]

"""Importação de vídeos (F2-2-T01, RF-01, RN-13, RNF-12) com mídia gerada pelo FFmpeg.

Os arquivos de teste são curtos e sintéticos (testsrc, sine), criados em tmp_path;
nada de mídia real entra no repositório (testing.md).
"""

from __future__ import annotations

import hashlib
import subprocess
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import Item, Job
from youchannel_engine.db.session import create_sqlite_engine, database_path
from youchannel_engine.jobs.queue import JobQueue, JobState
from youchannel_engine.jobs.worker import Worker
from youchannel_engine.pipeline.importer import importar as importar_mod
from youchannel_engine.pipeline.importer.handler import criar_handler_importar
from youchannel_engine.pipeline.importer.messages import (
    MOTIVO_CAMINHO_INEXISTENTE,
    MOTIVO_NAO_E_MIDIA,
    MOTIVO_SEM_FAIXA_DE_VIDEO,
    MOTIVO_TEMPO_ESGOTADO,
)
from youchannel_engine.pipeline.importer.probe import MediaInfo, ProbeError, probe_media

T0 = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)


def _ffmpeg(*argumentos: str) -> None:
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", *argumentos], check=True, timeout=120, capture_output=True
    )


def _video(caminho: Path, segundos: int = 1) -> Path:
    _ffmpeg(
        "-f",
        "lavfi",
        "-i",
        f"testsrc=size=160x120:rate=10:duration={segundos}",
        "-c:v",
        "mpeg4",
        "-pix_fmt",
        "yuv420p",
        str(caminho),
    )
    return caminho


def _audio(caminho: Path) -> Path:
    _ffmpeg(
        "-f",
        "lavfi",
        "-i",
        "sine=frequency=440:duration=1",
        "-c:a",
        "aac",
        str(caminho),
    )
    return caminho


def _audio_com_capa(pasta: Path) -> Path:
    audio = _audio(pasta / "faixa.m4a")
    capa = pasta / "capa.png"
    _ffmpeg("-f", "lavfi", "-i", "color=c=red:s=64x64", "-frames:v", "1", str(capa))
    saida = pasta / "com_capa.m4a"
    _ffmpeg(
        "-i",
        str(audio),
        "-i",
        str(capa),
        "-map",
        "0:a",
        "-map",
        "1:v",
        "-c:a",
        "copy",
        "-c:v",
        "mjpeg",
        "-disposition:v",
        "attached_pic",
        str(saida),
    )
    return saida


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    migrate_database(tmp_path / "dados")
    eng = create_sqlite_engine(database_path(tmp_path / "dados"))
    yield eng
    eng.dispose()


def _executa_importacao(engine: Engine, caminhos: list[str]) -> Job:
    fila = JobQueue(engine)
    job_id = fila.enqueue(None, "importar", payload={"paths": caminhos}, now=T0)
    handler = criar_handler_importar(engine)
    Worker(fila, {"importar": handler}).process_next(T0)
    with Session(engine) as session:
        job = session.get(Job, job_id)
        assert job is not None
        session.expunge(job)
        return job


def test_rf01_pasta_com_ignorados(engine: Engine, tmp_path: Path) -> None:
    pasta = tmp_path / "brutos"
    (pasta / "dia2").mkdir(parents=True)
    _video(pasta / "a.mp4")
    _video(pasta / "dia2" / "b.mp4")
    (pasta / "leia-me.txt").write_text("nao e video", encoding="utf-8")

    job = _executa_importacao(engine, [str(pasta)])

    assert job.state == JobState.CONCLUIDO
    assert job.progress == 100
    resultado: dict[str, Any] = job.result or {}
    assert resultado["imported"] == 2
    assert len(resultado["item_ids"]) == 2
    assert resultado["ignored"] == [
        {"path": str(pasta / "leia-me.txt"), "reason": MOTIVO_NAO_E_MIDIA}
    ]
    with Session(engine) as session:
        itens = session.scalars(select(Item).order_by(Item.source_path)).all()
        assert [item.state for item in itens] == ["importado", "importado"]
        assert {item.source_path for item in itens} == {
            str(pasta / "a.mp4"),
            str(pasta / "dia2" / "b.mp4"),
        }
        assert all(item.width == 160 and item.height == 120 for item in itens)
        assert all(item.duration_ms is not None and item.duration_ms > 0 for item in itens)
        assert all(item.warnings == [] for item in itens)


def test_rn13_sem_faixa_de_video(engine: Engine, tmp_path: Path) -> None:
    so_audio = _audio(tmp_path / "so_audio.m4a")
    com_capa = _audio_com_capa(tmp_path)
    video = _video(tmp_path / "video.mp4")

    job = _executa_importacao(engine, [str(so_audio), str(com_capa), str(video)])

    resultado: dict[str, Any] = job.result or {}
    assert resultado["imported"] == 1
    assert resultado["ignored"] == [
        {"path": str(so_audio), "reason": MOTIVO_SEM_FAIXA_DE_VIDEO},
        {"path": str(com_capa), "reason": MOTIVO_SEM_FAIXA_DE_VIDEO},
    ]


def test_rf01_aviso_acima_de_15_min_e_2_gb(
    engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    arquivo = _video(tmp_path / "longo.mp4")
    tamanho = arquivo.stat().st_size
    monkeypatch.setattr(importar_mod, "LIMITE_TAMANHO_BYTES", tamanho - 1)

    def sonda(_caminho: Path) -> MediaInfo:
        return MediaInfo(duration_ms=16 * 60 * 1000, width=1920, height=1080, has_video=True)

    resultado = importar_mod.importar_caminhos(engine, [str(arquivo)], sonda)

    assert len(resultado.item_ids) == 1
    with Session(engine) as session:
        item = session.get(Item, resultado.item_ids[0])
        assert item is not None
        assert item.warnings == [importar_mod.AVISO_DURACAO_ACIMA, importar_mod.AVISO_TAMANHO_ACIMA]


def test_rf01_video_dentro_dos_limites_sem_aviso(engine: Engine, tmp_path: Path) -> None:
    arquivo = _video(tmp_path / "curto.mp4")

    def sonda(_caminho: Path) -> MediaInfo:
        return MediaInfo(duration_ms=15 * 60 * 1000, width=1280, height=720, has_video=True)

    resultado = importar_mod.importar_caminhos(engine, [str(arquivo)], sonda)

    with Session(engine) as session:
        item = session.get(Item, resultado.item_ids[0])
        assert item is not None
        assert item.warnings == []


def test_rf01_hash_sha256_do_arquivo(engine: Engine, tmp_path: Path) -> None:
    arquivo = _video(tmp_path / "hash.mp4")
    esperado = hashlib.sha256(arquivo.read_bytes()).hexdigest()

    job = _executa_importacao(engine, [str(arquivo)])

    assert job.state == JobState.CONCLUIDO
    with Session(engine) as session:
        item = session.scalars(select(Item)).one()
        assert item.file_hash == esperado


def test_rf01_caminho_inexistente_vira_ignorado(engine: Engine, tmp_path: Path) -> None:
    faltando = str(tmp_path / "nao-existe.mp4")

    job = _executa_importacao(engine, [faltando])

    resultado: dict[str, Any] = job.result or {}
    assert resultado["imported"] == 0
    assert resultado["ignored"] == [{"path": faltando, "reason": MOTIVO_CAMINHO_INEXISTENTE}]


def test_rf01_payload_sem_paths_falha_de_vez(engine: Engine) -> None:
    fila = JobQueue(engine)
    job_id = fila.enqueue(None, "importar", payload={"outro": 1}, now=T0)

    Worker(fila, {"importar": criar_handler_importar(engine)}).process_next(T0)

    with Session(engine) as session:
        job = session.get(Job, job_id)
        assert job is not None
        assert job.state == JobState.FALHOU
        assert job.attempts == 0


def test_rf01_ffprobe_com_timeout_ignora_arquivo(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def expira(*_args: Any, **_kwargs: Any) -> None:
        raise subprocess.TimeoutExpired(cmd="ffprobe", timeout=60)

    monkeypatch.setattr(subprocess, "run", expira)

    with pytest.raises(ProbeError) as erro:
        probe_media(tmp_path / "x.mp4")

    assert erro.value.motivo == MOTIVO_TEMPO_ESGOTADO


def test_rf01_ffprobe_sem_shell_e_com_timeout(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    chamadas: list[tuple[Any, dict[str, Any]]] = []

    def captura(argumentos: Any, **kwargs: Any) -> subprocess.CompletedProcess[str]:
        chamadas.append((argumentos, kwargs))
        return subprocess.CompletedProcess(argumentos, 1, stdout="", stderr="")

    monkeypatch.setattr(subprocess, "run", captura)

    with pytest.raises(ProbeError):
        probe_media(tmp_path / "x.mp4")

    argumentos, kwargs = chamadas[0]
    assert isinstance(argumentos, list)
    assert kwargs.get("shell", False) is False
    assert kwargs["timeout"] > 0


def test_rf01_descobre_pastas_sem_repetir(engine: Engine, tmp_path: Path) -> None:
    arquivo = _video(tmp_path / "unico.mp4")

    job = _executa_importacao(engine, [str(arquivo), str(arquivo), str(tmp_path)])

    resultado: dict[str, Any] = job.result or {}
    assert resultado["imported"] == 1


def test_rf01_progresso_do_job_nao_trava_a_importacao(engine: Engine, tmp_path: Path) -> None:
    # Regressão: com a transação de escrita aberta durante o lote, a escrita de progresso
    # (outra conexão) esperava o lock de 30 s do SQLite e falhava.
    primeiro = _video(tmp_path / "um.mp4")
    segundo = _video(tmp_path / "dois.mp4")
    fila = JobQueue(engine)
    job_id = fila.enqueue(None, "importar", payload={"paths": []}, now=T0)

    def sonda_com_progresso(_caminho: Path) -> MediaInfo:
        fila.mark_progress(job_id, 1)
        return MediaInfo(duration_ms=1000, width=160, height=120, has_video=True)

    resultado = importar_mod.importar_caminhos(
        engine, [str(primeiro), str(segundo)], sonda_com_progresso
    )

    assert len(resultado.item_ids) == 2

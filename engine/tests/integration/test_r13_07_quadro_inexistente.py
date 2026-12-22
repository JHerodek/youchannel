"""R13-07: quadro que o FFmpeg não grava (código 0, sem arquivo) não conta como gerado (RF-20).

Vídeos sintéticos com a faixa de áudio mais longa que a de vídeo; sem rede e sem LLM.
"""

from __future__ import annotations

import subprocess
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import Derivative, Item, ItemMetadata, Job, Setting
from youchannel_engine.jobs.queue import JobQueue, JobState
from youchannel_engine.jobs.worker import Worker
from youchannel_engine.main import create_app
from youchannel_engine.pipeline.thumbnails.handler import criar_handler_thumbnails

TOKEN = "token-de-teste-da-sessao"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
T0 = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)


@pytest.fixture
def app(tmp_path: Path) -> Iterator[FastAPI]:
    migrate_database(tmp_path / "dados")
    aplicacao = create_app(Settings(port=8765, session_token=TOKEN, data_dir=tmp_path / "dados"))
    yield aplicacao
    aplicacao.state.engine.dispose()


def _video(caminho: Path, video_s: int, audio_s: int) -> Path:
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-i", f"testsrc=s=320x180:d={video_s}:r=10",
            "-f", "lavfi", "-i", f"sine=duration={audio_s}",
            "-c:v", "mpeg4", "-pix_fmt", "yuv420p", "-c:a", "aac", str(caminho),
        ],
        check=True, timeout=120, capture_output=True,
    )  # fmt: skip
    return caminho


def _gera(app: FastAPI, tmp_path: Path, video: Path) -> tuple[int, int]:
    engine = app.state.engine
    with Session(engine) as session:
        session.add(Setting(key="thumbnails_enabled", value="true"))
        item = Item(source_path=str(video), file_hash="h", state="transcrito", created_at=T0)
        session.add(item)
        session.flush()
        session.add(
            ItemMetadata(
                item_id=item.id, network="youtube", title="Título da capa",
                description="", hashtags=[], tags=[], adjusted=False, created_at=T0,
            )
        )  # fmt: skip
        session.commit()
        item_id = item.id
    fila = JobQueue(engine)
    job_id = fila.enqueue(item_id, "gerar_thumbnails")
    handler = criar_handler_thumbnails(engine, tmp_path / "dados" / "derivados")
    Worker(fila, {"gerar_thumbnails": handler}).process_next()
    return item_id, job_id


def _derivados(app: FastAPI) -> list[Derivative]:
    with Session(app.state.engine) as session:
        return list(session.scalars(select(Derivative).order_by(Derivative.id)).all())


def _job(app: FastAPI, job_id: int) -> Job:
    with Session(app.state.engine) as session:
        job = session.get(Job, job_id)
        assert job is not None
        return job


def _sem_saida(monkeypatch: pytest.MonkeyPatch, nomes: tuple[str, ...]) -> None:
    """Imita o FFmpeg que sai com código 0 sem gravar os quadros `nomes`."""
    original = subprocess.run

    def falso(comando: list[str], **opcoes: Any) -> Any:
        if "-ss" in comando and Path(comando[-1]).name.startswith(nomes):
            return subprocess.CompletedProcess(comando, 0, stdout="", stderr="")
        return original(comando, **opcoes)

    monkeypatch.setattr(subprocess, "run", falso)


@pytest.mark.parametrize(("extensao", "video_s"), [("mp4", 7), ("mp4", 2), ("mkv", 2)])
def test_r13_07_video_curto_com_audio_longo_nao_gera_quadro_fantasma(
    app: FastAPI, tmp_path: Path, extensao: str, video_s: int
) -> None:
    video = _video(tmp_path / f"bruto.{extensao}", video_s=video_s, audio_s=10)

    item_id, job_id = _gera(app, tmp_path, video)

    assert _job(app, job_id).state == JobState.CONCLUIDO
    derivados = _derivados(app)
    assert sorted(d.kind for d in derivados) == ["capa", "thumbnail", "thumbnail", "thumbnail"]
    for derivado in derivados:
        assert Path(derivado.path).stat().st_size > 0
        assert derivado.params is not None and derivado.params["tempo_s"] < video_s
    resposta = TestClient(app).get(f"/api/v1/videos/{item_id}/miniaturas", headers=AUTH)
    assert resposta.status_code == 200
    assert len(resposta.json()["items"]) == 4


def test_r13_07_sem_quadro_valido_o_job_nao_conclui(
    app: FastAPI, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    video = _video(tmp_path / "bruto.mp4", video_s=3, audio_s=3)
    # Sobra de uma execução anterior não pode passar por quadro recém-extraído.
    pasta = tmp_path / "dados" / "derivados" / "thumbnails-1"
    pasta.mkdir(parents=True)
    for numero in (1, 2, 3):
        (pasta / f"quadro-{numero}.jpg").write_bytes(b"antigo")
    _sem_saida(monkeypatch, ("quadro-",))

    _, job_id = _gera(app, tmp_path, video)

    job = _job(app, job_id)
    assert job.state == JobState.NA_FILA  # retentável
    assert "nenhum quadro" in (job.error or "")
    assert _derivados(app) == []


def test_r13_07_quadro_ausente_fica_fora_da_contagem_e_da_capa(
    app: FastAPI, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    video = _video(tmp_path / "bruto.mp4", video_s=3, audio_s=3)
    _sem_saida(monkeypatch, ("quadro-2",))

    _, job_id = _gera(app, tmp_path, video)

    job = _job(app, job_id)
    assert job.state == JobState.CONCLUIDO
    assert job.result is not None and job.result["quadros"] == 2
    assert sorted(d.kind for d in _derivados(app)) == ["capa", "thumbnail", "thumbnail"]


@pytest.mark.parametrize("conteudo", [None, b""])
def test_r13_07_lista_ignora_arquivo_ausente_ou_vazio(
    app: FastAPI, tmp_path: Path, conteudo: bytes | None
) -> None:
    item_id, _ = _gera(app, tmp_path, _video(tmp_path / "bruto.mp4", video_s=3, audio_s=3))
    perdido = _derivados(app)[0]
    caminho = Path(perdido.path)
    caminho.unlink()
    if conteudo is not None:
        caminho.write_bytes(conteudo)
    client = TestClient(app, raise_server_exceptions=False)

    resposta = client.get(f"/api/v1/videos/{item_id}/miniaturas", headers=AUTH)

    assert resposta.status_code == 200
    ids = [m["id"] for m in resposta.json()["items"]]
    assert len(ids) == 3 and perdido.id not in ids
    escolha = client.put(f"/api/v1/videos/{item_id}/miniaturas/{perdido.id}/escolha", headers=AUTH)
    assert escolha.status_code == 404

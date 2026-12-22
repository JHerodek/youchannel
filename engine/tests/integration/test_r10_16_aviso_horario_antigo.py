"""R10-16: vídeo que o YouTube já recebeu com o horário antigo gera aviso para ajustar no Studio."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from test_r7_1_sem_duplicar import AUTH, TOKEN, YouTubeFalso, _envia, _semeia

from youchannel_engine import settings_store
from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import Publication
from youchannel_engine.jobs.errors import TemporaryJobError
from youchannel_engine.jobs.retry import MAX_RETRIES
from youchannel_engine.main import create_app
from youchannel_engine.publishers.youtube import YouTubePublisher


@pytest.fixture
def app(tmp_path: Path) -> Iterator[FastAPI]:
    dados = tmp_path / "dados"
    migrate_database(dados)
    aplicacao = create_app(Settings(port=8765, session_token=TOKEN, data_dir=dados))
    yield aplicacao
    aplicacao.state.engine.dispose()


def _horario(app: FastAPI, publicacao_id: int) -> datetime:
    with Session(app.state.engine) as session:
        publicacao = session.get(Publication, publicacao_id)
        assert publicacao is not None and publicacao.scheduled_for is not None
        return publicacao.scheduled_for


def _define_horario(app: FastAPI, publicacao_id: int, horario: datetime) -> None:
    with Session(app.state.engine) as session:
        publicacao = session.get(Publication, publicacao_id)
        assert publicacao is not None
        publicacao.scheduled_for = horario
        session.commit()


def _reagendar(app: FastAPI, publicacao_id: int, horario: datetime) -> None:
    resposta = TestClient(app).post(
        f"/api/v1/publications/{publicacao_id}/reagendar",
        headers=AUTH,
        json={"scheduled_for": horario.isoformat()},
    )
    assert resposta.status_code == 200


def _publicacao(app: FastAPI, publicacao_id: int) -> dict[str, Any]:
    cliente = TestClient(app)
    lista = cliente.get("/api/v1/publications", headers=AUTH).json()["items"]
    item = next(p for p in lista if p["id"] == publicacao_id)
    detalhe = cliente.get(f"/api/v1/publications/{publicacao_id}", headers=AUTH).json()
    assert detalhe["stale_publish_at"] == item["stale_publish_at"]
    return dict(item)


def _falha_no_primeiro_envio(app: FastAPI, adaptador: YouTubePublisher, pid: int) -> None:
    with pytest.raises(TemporaryJobError):
        _envia(app, pid, adaptador, MAX_RETRIES)  # última tentativa: vai a `falhou`


@pytest.mark.parametrize("antes", [timedelta(minutes=-1), timedelta(hours=1)])
def test_r10_16_video_ja_enviado_com_horario_antigo_gera_aviso(
    app: FastAPI, tmp_path: Path, antes: timedelta
) -> None:
    # -1 min: envio imediato, o vídeo já ficou público; +1 h: foi com o `publishAt` antigo.
    rede = YouTubeFalso()
    adaptador = YouTubePublisher(rede)
    pid = _semeia(app, tmp_path, "youtube")
    _define_horario(app, pid, datetime.now(UTC) + antes)
    antigo = _horario(app, pid)
    _falha_no_primeiro_envio(app, adaptador, pid)

    _reagendar(app, pid, datetime.now(UTC) + timedelta(hours=5))
    _envia(app, pid, adaptador)

    publicacao = _publicacao(app, pid)
    assert publicacao["state"] == "publicado"
    assert datetime.fromisoformat(publicacao["stale_publish_at"]) == antigo
    assert len(rede.sessoes) == 1


def test_r10_16_envio_normal_nao_gera_aviso(app: FastAPI, tmp_path: Path) -> None:
    adaptador = YouTubePublisher(YouTubeFalso(perde_resposta=False))
    pid = _semeia(app, tmp_path, "youtube")
    _envia(app, pid, adaptador)

    assert _publicacao(app, pid)["state"] == "publicado"
    assert _publicacao(app, pid)["stale_publish_at"] is None


def test_r10_16_retomada_sem_mudar_o_horario_nao_gera_aviso(app: FastAPI, tmp_path: Path) -> None:
    adaptador = YouTubePublisher(YouTubeFalso())
    pid = _semeia(app, tmp_path, "youtube")
    with pytest.raises(TemporaryJobError):
        _envia(app, pid, adaptador)  # volta a `enfileirada`; a retomada usa o mesmo horário
    _envia(app, pid, adaptador, 1)

    assert _publicacao(app, pid)["state"] == "publicado"
    assert _publicacao(app, pid)["stale_publish_at"] is None


def test_r10_16_video_nao_publico_nao_gera_aviso(app: FastAPI, tmp_path: Path) -> None:
    settings_store.gravar(app.state.engine, {"youtube_visibility": "private"})
    adaptador = YouTubePublisher(YouTubeFalso())
    pid = _semeia(app, tmp_path, "youtube")
    _falha_no_primeiro_envio(app, adaptador, pid)
    # R11-7: a rota de reagendar recusa horário passado; "Publicar agora" o torna devido já.
    resposta = TestClient(app).post(f"/api/v1/publications/{pid}/publicar-agora", headers=AUTH)
    assert resposta.status_code == 200
    _envia(app, pid, adaptador)

    assert _publicacao(app, pid)["state"] == "publicado"
    assert _publicacao(app, pid)["stale_publish_at"] is None

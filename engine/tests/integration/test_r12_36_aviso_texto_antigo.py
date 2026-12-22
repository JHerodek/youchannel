"""R12-36: vídeo adotado de sessão aberta com outro texto gera aviso para ajustar na rede."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
import test_r12_30_repetir_aprovado as r30
from fastapi.testclient import TestClient
from sqlalchemy import Engine, delete, select
from sqlalchemy.orm import Session
from test_r7_1_sem_duplicar import AUTH, TOKEN, YouTubeFalso, _envia
from test_r12_30_repetir_aprovado import Cenario

from youchannel_engine import settings_store
from youchannel_engine.core.config import Settings
from youchannel_engine.db.models import Item, Job, Publication
from youchannel_engine.jobs.errors import TemporaryJobError
from youchannel_engine.main import create_app
from youchannel_engine.publishers.youtube import YouTubePublisher

cenario, engine, llm = r30.cenario, r30.engine, r30.llm


def _video(cenario: Cenario, tmp_path: Path) -> None:
    arquivo = tmp_path / "video.mp4"
    arquivo.write_bytes(b"x" * 2048)
    with Session(cenario.engine) as session:
        session.get_one(Item, cenario.item_id).source_path = str(arquivo)
        session.commit()


def _envia_youtube(cenario: Cenario, adaptador: YouTubePublisher) -> int:
    """Chega a hora da publicação ativa do YouTube e o job de envio roda."""
    with Session(cenario.engine) as session:
        # Os quadros da capa, enfileirados após os metadados, já terminaram.
        session.execute(delete(Job).where(Job.kind != "metadados"))
        publicacao = session.scalars(
            select(Publication).where(
                Publication.network == "youtube", Publication.state != "cancelado"
            )
        ).one()
        publicacao.state = "enfileirada"
        publicacao.scheduled_for = datetime.now(UTC) - timedelta(minutes=1)
        session.commit()
        pid = publicacao.id
    app: Any = SimpleNamespace(state=SimpleNamespace(engine=cenario.engine))
    _envia(app, pid, adaptador)
    return pid


def _detalhe(banco: Engine, tmp_path: Path, pid: int) -> dict[str, Any]:
    app = create_app(Settings(port=8765, session_token=TOKEN, data_dir=tmp_path / "dados"))
    try:
        resposta = TestClient(app).get(f"/api/v1/publications/{pid}", headers=AUTH)
        detalhe: dict[str, Any] = resposta.json()
    finally:
        app.state.engine.dispose()
    assert detalhe["state"] == "publicado"
    return detalhe


def test_r12_36_video_adotado_com_texto_antigo_avisa(cenario: Cenario, tmp_path: Path) -> None:
    _video(cenario, tmp_path)
    rede = YouTubeFalso()
    adaptador = YouTubePublisher(rede)
    cenario.aprova()
    with pytest.raises(TemporaryJobError):
        _envia_youtube(cenario, adaptador)  # o arquivo chegou inteiro; a resposta se perdeu

    cenario.repete()
    cenario.aprova()
    pid = _envia_youtube(cenario, adaptador)

    assert len(rede.sessoes) == 1
    assert _detalhe(cenario.engine, tmp_path, pid)["stale_text"] is True


def test_r12_36_retomada_com_o_mesmo_texto_nao_avisa(cenario: Cenario, tmp_path: Path) -> None:
    _video(cenario, tmp_path)
    rede = YouTubeFalso()
    adaptador = YouTubePublisher(rede)
    cenario.aprova()
    with pytest.raises(TemporaryJobError):
        _envia_youtube(cenario, adaptador)

    pid = _envia_youtube(cenario, adaptador)

    assert len(rede.sessoes) == 1
    assert _detalhe(cenario.engine, tmp_path, pid)["stale_text"] is False


def test_r12_36_sem_sessao_antiga_nao_avisa(cenario: Cenario, tmp_path: Path) -> None:
    _video(cenario, tmp_path)
    rede = YouTubeFalso(perde_resposta=False)
    cenario.aprova()
    cenario.repete()
    cenario.aprova()

    pid = _envia_youtube(cenario, YouTubePublisher(rede))

    assert _detalhe(cenario.engine, tmp_path, pid)["stale_text"] is False


def test_r12_36_aviso_de_visibilidade_continua(cenario: Cenario, tmp_path: Path) -> None:
    _video(cenario, tmp_path)
    settings_store.gravar(cenario.engine, {"youtube_visibility": "public"})
    rede = YouTubeFalso()
    adaptador = YouTubePublisher(rede)
    cenario.aprova()
    with pytest.raises(TemporaryJobError):
        _envia_youtube(cenario, adaptador)

    cenario.repete()
    settings_store.gravar(cenario.engine, {"youtube_visibility": "private"})
    cenario.aprova()
    pid = _envia_youtube(cenario, adaptador)

    detalhe = _detalhe(cenario.engine, tmp_path, pid)
    assert detalhe["stale_visibility"] == "public"
    assert detalhe["stale_text"] is True

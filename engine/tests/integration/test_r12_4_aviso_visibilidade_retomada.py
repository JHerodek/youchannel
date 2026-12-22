"""R12-4: vídeo recuperado de sessão com outra visibilidade gera aviso para ajustar no Studio."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_r7_1_sem_duplicar import AUTH, TOKEN, YouTubeFalso, _envia, _semeia

from youchannel_engine import settings_store
from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import Account, ItemMetadata, Publication
from youchannel_engine.jobs.errors import TemporaryJobError
from youchannel_engine.jobs.retry import MAX_RETRIES
from youchannel_engine.main import create_app
from youchannel_engine.pipeline.automatico import cria_publicacoes
from youchannel_engine.publishers.youtube import YouTubePublisher
from youchannel_engine.scheduler.crosspost import Regra


@pytest.fixture
def app(tmp_path: Path) -> Iterator[FastAPI]:
    dados = tmp_path / "dados"
    migrate_database(dados)
    aplicacao = create_app(Settings(port=8765, session_token=TOKEN, data_dir=dados))
    yield aplicacao
    aplicacao.state.engine.dispose()


def _visibilidade(app: FastAPI, valor: str) -> None:
    settings_store.gravar(app.state.engine, {"youtube_visibility": valor})


def _aviso(app: FastAPI, publicacao_id: int) -> str | None:
    cliente = TestClient(app)
    detalhe = cliente.get(f"/api/v1/publications/{publicacao_id}", headers=AUTH).json()
    assert detalhe["state"] == "publicado"
    aviso: str | None = detalhe["stale_visibility"]
    return aviso


@pytest.mark.parametrize(("nova", "esperado"), [("private", "public"), ("public", None)])
def test_r12_4_retomada_avisa_so_se_a_visibilidade_mudou(
    app: FastAPI, tmp_path: Path, nova: str, esperado: str | None
) -> None:
    _visibilidade(app, "public")
    rede = YouTubeFalso()
    adaptador = YouTubePublisher(rede)
    pid = _semeia(app, tmp_path, "youtube")
    with pytest.raises(TemporaryJobError):
        _envia(app, pid, adaptador)  # o arquivo chegou inteiro; a resposta final se perdeu

    _visibilidade(app, nova)
    _envia(app, pid, adaptador, 1)

    assert len(rede.sessoes) == 1
    assert _aviso(app, pid) == esperado


def test_r12_4_recriada_apos_cancelar_tambem_avisa(app: FastAPI, tmp_path: Path) -> None:
    _visibilidade(app, "public")
    rede = YouTubeFalso()
    adaptador = YouTubePublisher(rede)
    pid = _semeia(app, tmp_path, "youtube")
    with pytest.raises(TemporaryJobError):
        _envia(app, pid, adaptador, MAX_RETRIES)
    resposta = TestClient(app).post(f"/api/v1/publications/{pid}/cancelar", headers=AUTH)
    assert resposta.status_code == 200
    _visibilidade(app, "private")

    agora = datetime.now(UTC)
    with Session(app.state.engine) as session:
        cancelada = session.get(Publication, pid)
        assert cancelada is not None
        conta = session.get(Account, cancelada.account_id)
        meta = session.get(ItemMetadata, cancelada.metadata_id)
        assert conta is not None and meta is not None
        regra = Regra("youtube", ("youtube",))
        cria_publicacoes(
            session, cancelada.item_id, regra, [conta], {"youtube": meta}, agora, agora
        )
        session.commit()
        nova = session.scalar(select(Publication.id).where(Publication.id != pid))
        assert nova is not None
    with Session(app.state.engine) as session:
        publicacao = session.get(Publication, nova)
        assert publicacao is not None
        publicacao.state = "enfileirada"
        session.commit()
    _envia(app, nova, adaptador)

    assert len(rede.sessoes) == 1
    assert _aviso(app, nova) == "public"

"""R8-2: trocar etapas ou recriar publicação cancelada não publica duas vezes."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session
from test_r7_1_sem_duplicar import (
    AUTH,
    InstagramFalso,
    YouTubeFalso,
    _envia,
    _publicar_agora,
    _resultado,
    _semeia,
    app,
)

from youchannel_engine.db.models import CrosspostRule, Item, Job, Publication, Transcript
from youchannel_engine.jobs.errors import TemporaryJobError
from youchannel_engine.jobs.queue import JobState
from youchannel_engine.jobs.retry import MAX_RETRIES
from youchannel_engine.pipeline.automatico import agenda_redes_faltantes
from youchannel_engine.publishers.instagram import InstagramPublisher
from youchannel_engine.publishers.youtube import YouTubePublisher
from youchannel_engine.scheduler.dispatch import ENFILEIRADA

__all__ = ["app"]


def _troca_etapas(app: FastAPI, publicacao_id: int) -> None:
    with Session(app.state.engine) as session:
        item_id = session.get_one(Publication, publicacao_id).item_id
        session.add(Transcript(item_id=item_id, language="pt", text="olá", segments=[]))
        session.commit()
    resposta = TestClient(app).put(
        f"/api/v1/videos/{item_id}/etapas", json={"etapas": {}}, headers=AUTH
    )
    assert resposta.status_code == 200
    with Session(app.state.engine) as session:  # a edição refeita termina
        session.execute(update(Job).values(state=JobState.CONCLUIDO))
        session.commit()


def _cancela_e_agenda_de_novo(app: FastAPI, publicacao_id: int, rede: str) -> int:
    resposta = TestClient(app).post(f"/api/v1/publications/{publicacao_id}/cancelar", headers=AUTH)
    assert resposta.status_code == 200
    agora = datetime.now(UTC)
    with Session(app.state.engine) as session:
        session.add(CrosspostRule(name="r", networks=[rede], interval_minutes=0))
        antiga = session.get_one(Publication, publicacao_id)
        item = session.get_one(Item, antiga.item_id)
        item.state = "aprovado"
        session.commit()
        agenda_redes_faltantes(session, item.id, agora + timedelta(hours=1), agora)
        nova = session.scalars(select(Publication).where(Publication.id != publicacao_id)).one()
        nova.state = ENFILEIRADA
        nova.scheduled_for = agora - timedelta(minutes=1)
        session.commit()
        return nova.id


def _perde_resposta(app: FastAPI, pid: int, adaptador: object) -> None:
    with pytest.raises(TemporaryJobError):
        _envia(app, pid, adaptador, MAX_RETRIES)  # type: ignore[arg-type]


def test_r8_2_youtube_trocar_etapas_nao_envia_de_novo(app: FastAPI, tmp_path: Path) -> None:
    rede = YouTubeFalso()
    adaptador = YouTubePublisher(rede)
    pid = _semeia(app, tmp_path, "youtube")
    _perde_resposta(app, pid, adaptador)

    _troca_etapas(app, pid)
    _publicar_agora(app, pid)
    _envia(app, pid, adaptador)

    assert rede.sessoes == ["https://upload.example/sessao-1"]
    assert len(rede.concluidas) == 1
    assert _resultado(app, pid) == ("publicado", "video000001")


def test_r8_2_instagram_trocar_etapas_nao_publica_de_novo(app: FastAPI, tmp_path: Path) -> None:
    rede = InstagramFalso()
    adaptador = InstagramPublisher(rede, espera=lambda _s: None)
    pid = _semeia(app, tmp_path, "instagram")
    _perde_resposta(app, pid, adaptador)

    _troca_etapas(app, pid)
    _publicar_agora(app, pid)
    _envia(app, pid, adaptador)

    assert rede.conteineres == ["100"]
    assert rede.publicados == ["100"]
    assert _resultado(app, pid) == ("publicado", "900")


def test_r8_2_instagram_conteiner_nao_publicado_nao_leva_o_video_antigo(
    app: FastAPI, tmp_path: Path
) -> None:
    rede = InstagramFalso()
    adaptador = InstagramPublisher(rede, espera=lambda _s: None)
    pid = _semeia(app, tmp_path, "instagram")
    with Session(app.state.engine) as session:
        publicacao = session.get_one(Publication, pid)
        publicacao.upload_url = "55"  # contêiner FINISHED com o vídeo de antes da troca
        publicacao.state = "falhou"
        session.commit()
    rede.publicados.append("outro")  # o próximo media_publish responde

    _troca_etapas(app, pid)
    with Session(app.state.engine) as session:
        session.get_one(Publication, pid).state = ENFILEIRADA
        session.commit()
    _envia(app, pid, adaptador)

    assert rede.conteineres == ["100"]
    assert rede.publicados[-1] == "100"


def test_r8_2_youtube_cancelada_e_agendada_de_novo_nao_envia_de_novo(
    app: FastAPI, tmp_path: Path
) -> None:
    rede = YouTubeFalso()
    adaptador = YouTubePublisher(rede)
    pid = _semeia(app, tmp_path, "youtube")
    _perde_resposta(app, pid, adaptador)

    nova = _cancela_e_agenda_de_novo(app, pid, "youtube")
    _envia(app, nova, adaptador)

    assert rede.sessoes == ["https://upload.example/sessao-1"]
    assert len(rede.concluidas) == 1
    assert _resultado(app, nova) == ("publicado", "video000001")


def test_r8_2_instagram_cancelada_e_agendada_de_novo_nao_publica_de_novo(
    app: FastAPI, tmp_path: Path
) -> None:
    rede = InstagramFalso()
    adaptador = InstagramPublisher(rede, espera=lambda _s: None)
    pid = _semeia(app, tmp_path, "instagram")
    _perde_resposta(app, pid, adaptador)

    nova = _cancela_e_agenda_de_novo(app, pid, "instagram")
    _envia(app, nova, adaptador)

    assert rede.conteineres == ["100"]
    assert rede.publicados == ["100"]
    assert _resultado(app, nova) == ("publicado", "900")

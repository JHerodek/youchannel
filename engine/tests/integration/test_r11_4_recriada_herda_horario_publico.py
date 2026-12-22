"""R11-4: publicação recriada a partir de uma cancelada mantém o aviso de horário antigo."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_r7_1_sem_duplicar import AUTH, YouTubeFalso, _envia, _semeia
from test_r10_16_aviso_horario_antigo import (
    _define_horario,
    _falha_no_primeiro_envio,
    _horario,
    _publicacao,
    app,
)

from youchannel_engine.db.models import Item, Publication
from youchannel_engine.pipeline.automatico import agenda_redes_faltantes
from youchannel_engine.publishers.youtube import YouTubePublisher
from youchannel_engine.scheduler.dispatch import ENFILEIRADA

__all__ = ["app"]


def test_r11_4_recriada_herda_o_horario_publico_da_sessao_e_avisa(
    app: FastAPI, tmp_path: Path
) -> None:
    rede = YouTubeFalso()
    adaptador = YouTubePublisher(rede)
    pid = _semeia(app, tmp_path, "youtube")
    _define_horario(app, pid, datetime.now(UTC) + timedelta(hours=1))
    antigo = _horario(app, pid)
    _falha_no_primeiro_envio(app, adaptador, pid)
    resposta = TestClient(app).post(f"/api/v1/publications/{pid}/cancelar", headers=AUTH)
    assert resposta.status_code == 200

    agora = datetime.now(UTC)
    with Session(app.state.engine) as session:
        item_id = session.get_one(Publication, pid).item_id
        session.get_one(Item, item_id).state = "aprovado"
        session.commit()
        agenda_redes_faltantes(session, item_id, agora + timedelta(hours=5), agora)
        nova = session.scalars(select(Publication).where(Publication.id != pid)).one()
        assert nova.upload_public_at == antigo
        nova.state = ENFILEIRADA
        nova.scheduled_for = agora - timedelta(minutes=1)
        session.commit()
        nova_id = nova.id

    _envia(app, nova_id, adaptador)

    publicacao = _publicacao(app, nova_id)
    assert publicacao["state"] == "publicado"
    assert datetime.fromisoformat(publicacao["stale_publish_at"]) == antigo
    assert len(rede.sessoes) == 1

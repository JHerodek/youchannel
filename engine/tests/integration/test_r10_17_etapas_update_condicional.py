"""R10-17: a troca de etapas não descarta a sessão de um envio que começou no meio."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_r7_1_sem_duplicar import AUTH, _semeia, app

from youchannel_engine.api.v1 import etapas
from youchannel_engine.db.models import Item, Job, Publication, Transcript
from youchannel_engine.scheduler import dispatch

__all__ = ["app"]

SESSAO = "https://upload.example/sessao-1"


def test_r10_17_envio_iniciado_no_meio_da_troca_de_etapas_da_409(
    app: FastAPI, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    publicacao_id = _semeia(app, tmp_path, "youtube")
    with Session(app.state.engine) as session:
        publicacao = session.get_one(Publication, publicacao_id)
        publicacao.state = dispatch.AGENDADO
        publicacao.scheduled_for = datetime.now(UTC) - timedelta(minutes=1)
        publicacao.upload_url = SESSAO
        item_id = publicacao.item_id
        session.add(Transcript(item_id=item_id, language="pt", text="olá", segments=[]))
        session.commit()
        jobs_antes = len(session.scalars(select(Job.id)).all())

    original = etapas._publicacao_ativa

    def le_e_o_envio_comeca(session: Session, video_id: int) -> bool:
        lido = original(session, video_id)
        assert dispatch._inicia_envio(app.state.engine, publicacao_id)
        return lido

    monkeypatch.setattr(etapas, "_publicacao_ativa", le_e_o_envio_comeca)
    resposta = TestClient(app).put(
        f"/api/v1/videos/{item_id}/etapas", json={"etapas": {"corte": False}}, headers=AUTH
    )

    assert resposta.status_code == 409
    assert "publicação enfileirada ou em andamento" in resposta.json()["detail"]
    with Session(app.state.engine) as session:
        publicacao = session.get_one(Publication, publicacao_id)
        assert publicacao.state == dispatch.PUBLICANDO
        assert publicacao.upload_url == SESSAO
        assert publicacao.previous_upload_url is None
        assert session.get_one(Item, item_id).etapas is None
        assert len(session.scalars(select(Job.id)).all()) == jobs_antes

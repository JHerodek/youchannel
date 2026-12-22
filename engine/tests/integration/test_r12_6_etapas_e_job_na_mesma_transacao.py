"""R12-6: a troca de etapas e o job de edição são gravados juntos, ou nenhum dos dois."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_r7_1_sem_duplicar import AUTH, _semeia, app

from youchannel_engine.db.models import Item, Job, Publication, Transcript
from youchannel_engine.jobs.queue import JobQueue
from youchannel_engine.scheduler import dispatch

__all__ = ["app"]

SESSAO = "https://upload.example/sessao-1"


@pytest.mark.parametrize("momento", ["antes_de_enfileirar", "depois_de_enfileirar"])
def test_r12_6_falha_no_enfileiramento_nao_deixa_etapas_sem_job(
    app: FastAPI, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, momento: str
) -> None:
    publicacao_id = _semeia(app, tmp_path, "youtube")
    with Session(app.state.engine) as session:
        publicacao = session.get_one(Publication, publicacao_id)
        publicacao.state = dispatch.AGENDADO
        publicacao.upload_url = SESSAO
        item_id = publicacao.item_id
        session.add(Transcript(item_id=item_id, language="pt", text="olá", segments=[]))
        session.commit()
        jobs_antes = len(session.scalars(select(Job.id)).all())

    original = JobQueue.enqueue

    def cai(self: JobQueue, *args: Any, **kwargs: Any) -> int:
        if momento == "depois_de_enfileirar":
            original(self, *args, **kwargs)
        raise RuntimeError("queda simulada")

    monkeypatch.setattr(JobQueue, "enqueue", cai)
    with pytest.raises(RuntimeError, match="queda simulada"):
        TestClient(app).put(
            f"/api/v1/videos/{item_id}/etapas", json={"etapas": {"corte": False}}, headers=AUTH
        )

    with Session(app.state.engine) as session:
        etapas_gravadas = session.get_one(Item, item_id).etapas is not None
        job_gravado = len(session.scalars(select(Job.id)).all()) > jobs_antes
        assert etapas_gravadas == job_gravado
        if momento == "antes_de_enfileirar":
            assert not etapas_gravadas
            assert session.get_one(Publication, publicacao_id).upload_url == SESSAO

"""R12-15: duas trocas de etapas simultâneas não podem criar duas cadeias de edição."""

from __future__ import annotations

import threading
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from test_r7_1_sem_duplicar import AUTH, _semeia, app

from youchannel_engine.api.v1 import etapas
from youchannel_engine.db.models import Job, Publication, Transcript
from youchannel_engine.jobs.chain import KIND_CORTAR_SILENCIOS
from youchannel_engine.scheduler.dispatch import AGENDADO

__all__ = ["app"]


def test_r12_15_trocas_simultaneas_criam_uma_so_cadeia_de_edicao(
    app: FastAPI, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    publicacao_id = _semeia(app, tmp_path, "youtube")
    with Session(app.state.engine) as session:
        publicacao = session.get_one(Publication, publicacao_id)
        publicacao.state = AGENDADO
        item_id = publicacao.item_id
        session.add(Transcript(item_id=item_id, language="pt", text="oi", segments=[]))
        session.commit()

    # As duas chamadas só seguem depois de ambas terem feito a primeira checagem.
    barreira = threading.Barrier(2, timeout=10)
    por_thread = threading.local()
    original = etapas._edicao_pendente

    def com_barreira(session: Session, video_id: int) -> bool:
        pendente = original(session, video_id)
        if not getattr(por_thread, "esperou", False):
            por_thread.esperou = True
            barreira.wait()
        return pendente

    monkeypatch.setattr(etapas, "_edicao_pendente", com_barreira)
    respostas: list[int] = []

    def trocar(ativa: bool) -> None:
        resposta = TestClient(app).put(
            f"/api/v1/videos/{item_id}/etapas", json={"etapas": {"corte": ativa}}, headers=AUTH
        )
        respostas.append(resposta.status_code)

    chamadas = [threading.Thread(target=trocar, args=(ativa,)) for ativa in (True, False)]
    for chamada in chamadas:
        chamada.start()
    for chamada in chamadas:
        chamada.join()

    with Session(app.state.engine) as session:
        jobs = session.scalar(
            select(func.count()).select_from(Job).where(Job.kind == KIND_CORTAR_SILENCIOS)
        )
    assert jobs == 1
    assert sorted(respostas) == [200, 409]

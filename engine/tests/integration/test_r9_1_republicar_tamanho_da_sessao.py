"""R9-1: recriar uma publicação cancelada leva a sessão do YouTube e o tamanho dela."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session
from test_r8_1_sessao_com_tamanho_antigo import (
    AUTH,
    SESSAO_1,
    SESSAO_2,
    TAMANHO,
    TAMANHO_NOVO,
    Resposta,
    YouTubeFalso,
    _envia,
    _publicacao,
    _semeia,
    app,
)

from youchannel_engine.db.models import Derivative, Item, Job, Publication
from youchannel_engine.jobs.errors import TemporaryJobError
from youchannel_engine.jobs.queue import JobState
from youchannel_engine.jobs.retry import MAX_RETRIES
from youchannel_engine.pipeline.automatico import agenda_redes_faltantes
from youchannel_engine.scheduler.dispatch import ENFILEIRADA

__all__ = ["app"]


class YouTubeExigente(YouTubeFalso):
    """Como a rede real: a sessão só responde a consultas com o total com que foi aberta."""

    def __call__(
        self, metodo: str, url: str, cabecalhos: dict[str, str], corpo: bytes, timeout: float
    ) -> Resposta:
        intervalo = cabecalhos.get("Content-Range", "")
        if (
            url == SESSAO_1
            and intervalo.startswith("bytes */")
            and intervalo != f"bytes */{TAMANHO}"
        ):
            self.consultas.append((url, intervalo))
            return 400, {}, b""
        return super().__call__(metodo, url, cabecalhos, corpo, timeout)


def _cancela(app: FastAPI, pid: int) -> None:
    resposta = TestClient(app).post(f"/api/v1/publications/{pid}/cancelar", headers=AUTH)
    assert resposta.status_code == 200


def _liga_o_corte(app: FastAPI, tmp_path: Path, item_id: int) -> None:
    resposta = TestClient(app).put(
        f"/api/v1/videos/{item_id}/etapas", json={"etapas": {"corte": True}}, headers=AUTH
    )
    assert resposta.status_code == 200
    derivado = tmp_path / "corte.mp4"
    derivado.write_bytes(b"y" * TAMANHO_NOVO)
    with Session(app.state.engine) as session:
        session.add(Derivative(item_id=item_id, kind="corte", path=str(derivado)))
        session.execute(update(Job).values(state=JobState.CONCLUIDO))  # a edição terminou
        session.commit()


def _agenda_as_que_faltam(app: FastAPI, item_id: int, antiga: int) -> int:
    agora = datetime.now(UTC)
    with Session(app.state.engine) as session:
        session.get_one(Item, item_id).state = "aprovado"
        session.commit()
        agenda_redes_faltantes(session, item_id, agora + timedelta(hours=1), agora)
        nova = session.scalars(select(Publication).where(Publication.id != antiga)).one()
        nova.state = ENFILEIRADA
        nova.scheduled_for = agora - timedelta(minutes=1)
        session.commit()
        return nova.id


def test_r9_1_republicar_cancelada_consulta_a_sessao_com_o_tamanho_dela(
    app: FastAPI, tmp_path: Path
) -> None:
    rede = YouTubeExigente()
    pid, item_id = _semeia(app, tmp_path)
    with pytest.raises(TemporaryJobError):
        _envia(app, pid, rede, MAX_RETRIES)  # última tentativa: vai a `falhou`
    _cancela(app, pid)
    _liga_o_corte(app, tmp_path, item_id)
    nova = _agenda_as_que_faltam(app, item_id, pid)
    assert _publicacao(app, nova).upload_size == TAMANHO

    _envia(app, nova, rede)

    assert rede.consultas[-2] == (SESSAO_1, f"bytes */{TAMANHO}")
    assert rede.envios[-1] == (SESSAO_2, f"bytes 0-{TAMANHO_NOVO - 1}/{TAMANHO_NOVO}")
    publicacao = _publicacao(app, nova)
    assert (publicacao.state, publicacao.external_id) == ("publicado", "video000002")


def test_r9_1_cancelada_antiga_sem_tamanho_segue_como_antes(app: FastAPI, tmp_path: Path) -> None:
    rede = YouTubeExigente(primeira_conclui=True)
    pid, item_id = _semeia(app, tmp_path)
    with pytest.raises(TemporaryJobError):
        _envia(app, pid, rede, MAX_RETRIES)
    with Session(app.state.engine) as session:  # linha anterior à migração 0015
        session.get_one(Publication, pid).upload_size = None
        session.commit()
    _cancela(app, pid)
    nova = _agenda_as_que_faltam(app, item_id, pid)
    assert _publicacao(app, nova).upload_size is None

    _envia(app, nova, rede)

    assert rede.sessoes == [SESSAO_1]
    assert _publicacao(app, nova).external_id == "video000001"

"""R17-04: a análise de comentários não roda duas vezes ao mesmo tempo (RF-33, FL-05).

Banco SQLite real, fila real e rota real. O LLM é falso.
"""

from __future__ import annotations

import json
import re
import threading
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from youchannel_engine.comments.analysis.job import (
    KIND_ANALISAR_COMENTARIOS,
    SETTING_ANALISE_SEMANAL,
    criar_handler_analisar_comentarios,
)
from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import ClassificacaoDoComentario, Comentario, Job, Setting
from youchannel_engine.jobs.queue import JobQueue, JobState
from youchannel_engine.jobs.rotinas import KIND_ANALISAR_COMENTARIOS_SEMANAL
from youchannel_engine.jobs.worker import JobContext
from youchannel_engine.main import create_app

TOKEN = "token-de-teste-da-sessao"
AGORA = datetime(2026, 12, 22, 9, 0, tzinfo=UTC)
ESPERA_S = 10.0


class LLMLento:
    """Segura a primeira chamada até o teste liberar; conta as chamadas."""

    def __init__(self) -> None:
        self.entrou = threading.Event()
        self.liberar = threading.Event()
        self.chamadas_de_classificacao = 0
        self.chamadas_de_temas = 0

    def complete(self, system: str, user: str) -> str:
        numeros = list(range(1, len(re.findall(r"^\d+\. ", user, flags=re.MULTILINE)) + 1))
        classifica = "classifica" in system
        if classifica:
            self.chamadas_de_classificacao += 1
        else:
            self.chamadas_de_temas += 1
        self.entrou.set()
        assert self.liberar.wait(ESPERA_S)
        if classifica:
            return json.dumps(
                {"classificacoes": [{"n": n, "categoria": "pedido_de_tema"} for n in numeros]}
            )
        return json.dumps({"temas": [{"tema": "edição", "n": numeros}]})


@pytest.fixture
def app(tmp_path: Path) -> Iterator[FastAPI]:
    migrate_database(tmp_path / "dados")
    aplicacao = create_app(Settings(port=8765, session_token=TOKEN, data_dir=tmp_path / "dados"))
    with Session(aplicacao.state.engine) as session:
        for n in (1, 2, 3):
            session.add(
                Comentario(
                    rede="youtube",
                    id_externo=f"c{n}",
                    id_video_externo="vid01",
                    texto=f"Faz um vídeo sobre edição? {n}",
                    publicado_em=AGORA,
                    curtidas=0,
                    coletado_em=AGORA,
                )
            )
        session.commit()
    yield aplicacao
    aplicacao.state.engine.dispose()


def _analisar(app: FastAPI) -> int:
    cliente = TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"})
    resposta = cliente.post("/api/v1/comentarios/analisar")
    assert resposta.status_code == 202
    return int(resposta.json()["job_id"])


def _jobs(app: FastAPI) -> list[int]:
    with Session(app.state.engine) as session:
        return list(session.scalars(select(Job.id).order_by(Job.id)))


def _desliga_semanal(app: FastAPI) -> None:
    with Session(app.state.engine) as session:
        session.add(Setting(key=SETTING_ANALISE_SEMANAL, value="desligada"))
        session.commit()


def test_r17_04_dois_cliques_nao_criam_dois_jobs(app: FastAPI) -> None:
    primeiro = _analisar(app)

    assert _analisar(app) == primeiro
    assert _jobs(app) == [primeiro]


@pytest.mark.parametrize("estado", [JobState.EM_EXECUCAO, JobState.AGUARDANDO_QUOTA])
def test_r17_04_analise_em_curso_e_devolvida(app: FastAPI, estado: JobState) -> None:
    primeiro = _analisar(app)
    with Session(app.state.engine) as session:
        job = session.get(Job, primeiro)
        assert job is not None
        job.state = estado
        session.commit()

    assert _analisar(app) == primeiro
    assert _jobs(app) == [primeiro]


def test_r17_04_clique_durante_a_semanal_devolve_a_semanal(app: FastAPI) -> None:
    semanal = app.state.queue.enqueue(None, KIND_ANALISAR_COMENTARIOS_SEMANAL)

    assert _analisar(app) == semanal
    assert _jobs(app) == [semanal]


def test_r17_04_semanal_desligada_na_fila_nao_substitui_a_manual(app: FastAPI) -> None:
    """A semanal na fila com a opção desligada não vai analisar nada."""
    semanal = app.state.queue.enqueue(None, KIND_ANALISAR_COMENTARIOS_SEMANAL)
    _desliga_semanal(app)

    assert _analisar(app) != semanal


@pytest.mark.parametrize("estado", [JobState.CONCLUIDO, JobState.FALHOU, JobState.CANCELADO])
def test_r17_04_analise_encerrada_nao_impede_outra(app: FastAPI, estado: JobState) -> None:
    primeiro = _analisar(app)
    with Session(app.state.engine) as session:
        job = session.get(Job, primeiro)
        assert job is not None
        job.state = estado
        session.commit()

    assert _analisar(app) != primeiro


@pytest.mark.parametrize("segunda_e_semanal", [False, True])
def test_r17_04_execucoes_simultaneas_nao_duplicam(app: FastAPI, segunda_e_semanal: bool) -> None:
    """Semanal e manual (ou job repetido) em dois workers: uma chamada por comentário."""
    motor = app.state.engine
    fila = JobQueue(motor)
    llm = LLMLento()
    erros: list[Exception] = []

    def executa(semanal: bool) -> threading.Thread:
        handler = criar_handler_analisar_comentarios(
            motor, lambda: llm, lambda: AGORA, semanal=semanal
        )
        job_id = fila.enqueue(None, KIND_ANALISAR_COMENTARIOS, None, now=AGORA)
        ctx = JobContext(job_id, None, KIND_ANALISAR_COMENTARIOS, 1, None, fila)

        def roda() -> None:
            try:
                handler(ctx)
            except Exception as erro:
                erros.append(erro)

        thread = threading.Thread(target=roda, daemon=True)
        thread.start()
        return thread

    primeira = executa(semanal=False)
    assert llm.entrou.wait(ESPERA_S)
    segunda = executa(semanal=segunda_e_semanal)
    segunda.join(1.0)  # tempo para a segunda chegar ao LLM, se nada a segurar
    llm.liberar.set()
    primeira.join(ESPERA_S)
    segunda.join(ESPERA_S)

    assert not primeira.is_alive() and not segunda.is_alive()
    assert erros == []
    assert (llm.chamadas_de_classificacao, llm.chamadas_de_temas) == (1, 1)
    with Session(motor) as session:
        assert len(session.scalars(select(ClassificacaoDoComentario)).all()) == 3

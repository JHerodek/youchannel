"""R12-31: falha na chamada de temas não pode deixar a análise concluída sem temas (FL-05, RF-33).

Banco SQLite real e fila real. O LLM é falso.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import Engine, delete, select
from sqlalchemy.orm import Session

from youchannel_engine.comments.analysis.job import (
    KIND_ANALISAR_COMENTARIOS,
    criar_handler_analisar_comentarios,
)
from youchannel_engine.db.models import Base, Comentario, Job, Setting, TemaSugerido
from youchannel_engine.db.session import create_sqlite_engine
from youchannel_engine.jobs.queue import JobQueue, JobState
from youchannel_engine.jobs.worker import Worker
from youchannel_engine.pipeline.metadata.http import verifica_status

AGORA = datetime(2026, 12, 22, 9, 0, tzinfo=UTC)
DEPOIS = AGORA + timedelta(hours=1)


class LLMInstavel:
    """Classifica tudo como pedido de tema; a chamada de temas falha nas primeiras vezes (503)."""

    def __init__(self, falhas: int = 0, tema: str | None = "edição no celular") -> None:
        self.falhas = falhas
        self.tema = tema
        self.chamadas_de_classificacao = 0
        self.chamadas_de_temas = 0

    def complete(self, system: str, user: str) -> str:
        numeros = list(range(1, len(re.findall(r"^\d+\. ", user, flags=re.MULTILINE)) + 1))
        if "classifica" in system:
            self.chamadas_de_classificacao += 1
            return json.dumps(
                {"classificacoes": [{"n": n, "categoria": "pedido_de_tema"} for n in numeros]}
            )
        self.chamadas_de_temas += 1
        if self.falhas:
            self.falhas -= 1
            verifica_status(503, {})
        temas = [] if self.tema is None else [{"tema": self.tema, "n": numeros}]
        return json.dumps({"temas": temas})


def _comenta(engine: Engine, *ids: int) -> None:
    with Session(engine) as session:
        for n in ids:
            session.add(
                Comentario(
                    rede="youtube",
                    id_externo=f"c{n}",
                    id_video_externo="vid01",
                    texto=f"Faz um vídeo sobre edição no celular? {n}",
                    publicado_em=AGORA,
                    curtidas=0,
                    coletado_em=AGORA,
                )
            )
        session.commit()


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    motor = create_sqlite_engine(tmp_path / "banco.sqlite")
    Base.metadata.create_all(motor)
    _comenta(motor, 1, 2, 3)
    yield motor
    motor.dispose()


def _roda(engine: Engine, llm: LLMInstavel, quando: datetime) -> None:
    """Executa o próximo job da fila no instante dado."""
    handler = criar_handler_analisar_comentarios(engine, lambda: llm, lambda: quando)
    assert Worker(JobQueue(engine), {KIND_ANALISAR_COMENTARIOS: handler}).process_next(quando)


def _analisa(engine: Engine, llm: LLMInstavel, quando: datetime) -> int:
    """Enfileira uma análise nova (como o "Analisar agora") e executa."""
    job_id = JobQueue(engine).enqueue(None, KIND_ANALISAR_COMENTARIOS, None, now=quando)
    _roda(engine, llm, quando)
    return job_id


def _estado(engine: Engine, job_id: int) -> str:
    with Session(engine) as session:
        job = session.get(Job, job_id)
        assert job is not None
        return str(job.state)


def _temas(engine: Engine) -> list[tuple[str, int]]:
    with Session(engine) as session:
        return [(t.tema, t.mencoes) for t in session.scalars(select(TemaSugerido)).all()]


def test_r12_31_retentativa_refaz_temas(engine: Engine) -> None:
    llm = LLMInstavel(falhas=1)
    job_id = _analisa(engine, llm, AGORA)
    assert _estado(engine, job_id) == JobState.NA_FILA
    assert _temas(engine) == []

    _roda(engine, llm, DEPOIS)

    assert _estado(engine, job_id) == JobState.CONCLUIDO
    assert llm.chamadas_de_classificacao == 1
    assert llm.chamadas_de_temas == 2
    assert _temas(engine) == [("edição no celular", 3)]


def test_r12_31_analisar_agora_recupera_temas(engine: Engine) -> None:
    llm = LLMInstavel(falhas=1)
    job_id = _analisa(engine, llm, AGORA)
    JobQueue(engine).cancel(job_id, now=AGORA)  # sem retentativa: só o "Analisar agora"

    _analisa(engine, llm, DEPOIS)

    assert llm.chamadas_de_temas == 2
    assert _temas(engine) == [("edição no celular", 3)]


@pytest.mark.parametrize("tema", ["edição no celular", None])
def test_r12_31_temas_em_dia_nao_chamam_llm(engine: Engine, tema: str | None) -> None:
    """Vale também quando a análise válida não achou tema nenhum."""
    _analisa(engine, LLMInstavel(tema=tema), AGORA)

    depois = LLMInstavel()
    _analisa(engine, depois, DEPOIS)

    assert (depois.chamadas_de_classificacao, depois.chamadas_de_temas) == (0, 0)


def test_r12_31_analise_anterior_a_marca_nao_chama_llm(engine: Engine) -> None:
    """Instalação que já tinha temas em dia antes da correção (sem a marca gravada)."""
    _analisa(engine, LLMInstavel(), AGORA)
    with Session(engine) as session:
        session.execute(delete(Setting))
        session.commit()

    depois = LLMInstavel()
    _analisa(engine, depois, DEPOIS)

    assert depois.chamadas_de_temas == 0


def test_r12_31_falha_mantem_ultima_analise_valida(engine: Engine) -> None:
    _analisa(engine, LLMInstavel(tema="tema antigo"), AGORA)
    _comenta(engine, 4)

    llm = LLMInstavel(falhas=1, tema="tema novo")
    _analisa(engine, llm, DEPOIS)
    assert _temas(engine) == [("tema antigo", 3)]

    _roda(engine, llm, DEPOIS + timedelta(hours=1))
    assert _temas(engine) == [("tema novo", 4)]

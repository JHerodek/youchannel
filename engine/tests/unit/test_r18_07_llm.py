"""R18-07: os pedidos de tema vão ao LLM em lotes; um lote falho não derruba os outros (RF-33).

Banco SQLite real, fila real. O LLM é falso.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from youchannel_engine.comments.analysis.job import (
    KIND_ANALISAR_COMENTARIOS,
    criar_handler_analisar_comentarios,
    temas_pendentes,
)
from youchannel_engine.db.models import Base, Comentario, Job, TemaSugerido
from youchannel_engine.db.session import create_sqlite_engine
from youchannel_engine.jobs.errors import QuotaExceededError
from youchannel_engine.jobs.queue import JobQueue, JobState
from youchannel_engine.jobs.worker import Worker
from youchannel_engine.pipeline.metadata.http import LLMRejectedError

AGORA = datetime(2026, 12, 22, 9, 0, tzinfo=UTC)
DEPOIS = AGORA + timedelta(hours=1)
TOTAL = 230
LOTE_MAXIMO = 50


class LLMDeLotes:
    """Todo comentário é pedido de tema. Guarda o tamanho de cada chamada de temas."""

    def __init__(self, falhas: dict[int, str | Exception] | None = None) -> None:
        self.falhas = falhas or {}  # número da chamada de temas (1..) -> resposta ou exceção
        self.tamanhos: list[int] = []
        self.textos: list[str] = []

    def complete(self, system: str, user: str) -> str:
        linhas = re.findall(r"^\d+\. (.*)$", user, flags=re.MULTILINE)
        numeros = list(range(1, len(linhas) + 1))
        if "classifica" in system:
            return json.dumps(
                {"classificacoes": [{"n": n, "categoria": "pedido_de_tema"} for n in numeros]}
            )
        self.tamanhos.append(len(linhas))
        self.textos.extend(linhas)
        falha = self.falhas.get(len(self.tamanhos))
        if isinstance(falha, Exception):
            raise falha
        if falha is not None:
            return falha
        return json.dumps({"temas": [{"tema": "Edição", "n": numeros}]})


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    motor = create_sqlite_engine(tmp_path / "banco.sqlite")
    Base.metadata.create_all(motor)
    _comenta(motor, range(1, TOTAL + 1))
    yield motor
    motor.dispose()


def _comenta(engine: Engine, numeros: range) -> None:
    with Session(engine) as session:
        for n in numeros:
            session.add(
                Comentario(
                    rede="youtube",
                    id_externo=f"c{n}",
                    id_video_externo="vid01",
                    texto=f"pedido {n}",
                    publicado_em=AGORA,
                    curtidas=0,
                    coletado_em=AGORA,
                )
            )
        session.commit()


def _analisa(engine: Engine, llm: LLMDeLotes, quando: datetime) -> str:
    handler = criar_handler_analisar_comentarios(engine, lambda: llm, lambda: quando)
    fila = JobQueue(engine)
    job_id = fila.enqueue(None, KIND_ANALISAR_COMENTARIOS, None, now=quando)
    assert Worker(fila, {KIND_ANALISAR_COMENTARIOS: handler}).process_next(quando)
    with Session(engine) as session:
        job = session.get(Job, job_id)
        assert job is not None
        return str(job.state)


def _temas(engine: Engine) -> list[tuple[str, int, list[str]]]:
    with Session(engine) as session:
        return [
            (t.tema, t.mencoes, list(t.exemplos))
            for t in session.scalars(select(TemaSugerido)).all()
        ]


def test_r18_07_pedidos_vao_em_lotes_e_temas_iguais_se_somam(engine: Engine) -> None:
    llm = LLMDeLotes()
    assert _analisa(engine, llm, AGORA) == JobState.CONCLUIDO
    assert llm.tamanhos == [50, 50, 50, 50, 30]
    assert max(llm.tamanhos) <= LOTE_MAXIMO
    assert llm.textos == [f"pedido {n}" for n in range(1, TOTAL + 1)]
    assert _temas(engine) == [("Edição", TOTAL, ["pedido 1", "pedido 2", "pedido 3"])]


@pytest.mark.parametrize(
    ("falha", "estado", "chamadas"),
    [
        ('{"temas": [{"tema": "trunc', JobState.NA_FILA, 5),
        (QuotaExceededError("quota"), JobState.AGUARDANDO_QUOTA, 2),
        (LLMRejectedError("recusa"), JobState.FALHOU, 2),
    ],
)
def test_r18_07_lote_falho_nao_derruba_os_outros(
    engine: Engine, falha: str | Exception, estado: JobState, chamadas: int
) -> None:
    llm = LLMDeLotes(falhas={2: falha})
    assert _analisa(engine, llm, AGORA) == estado
    assert len(llm.tamanhos) == chamadas
    salvos = TOTAL - LOTE_MAXIMO if chamadas == 5 else LOTE_MAXIMO
    assert _temas(engine) == [("Edição", salvos, ["pedido 1", "pedido 2", "pedido 3"])]
    with Session(engine) as session:
        assert temas_pendentes(session)  # a retentativa refaz os temas


def test_r18_07_falha_parcial_mantem_a_ultima_analise_valida(engine: Engine) -> None:
    _analisa(engine, LLMDeLotes(), AGORA)
    antes = _temas(engine)
    _comenta(engine, range(TOTAL + 1, TOTAL + 2))

    _analisa(engine, LLMDeLotes(falhas={2: "truncado"}), DEPOIS)

    assert _temas(engine) == antes
    with Session(engine) as session:
        assert temas_pendentes(session)

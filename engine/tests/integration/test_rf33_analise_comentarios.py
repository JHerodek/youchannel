"""Análise de comentários pelo LLM no job `analisar_comentarios` (RF-33, RN-18, F6-2-T03).

Banco SQLite real. O LLM é falso e devolve as respostas gravadas em `tests/contract/llm/`.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from youchannel_engine.comments.analysis.job import (
    KIND_ANALISAR_COMENTARIOS,
    SETTING_ANALISE_SEMANAL,
    criar_handler_analisar_comentarios,
)
from youchannel_engine.db.models import Base, Comentario, Setting, TemaSugerido
from youchannel_engine.db.session import create_sqlite_engine
from youchannel_engine.jobs.errors import TemporaryJobError
from youchannel_engine.jobs.queue import JobQueue
from youchannel_engine.jobs.worker import JobContext

AGORA = datetime(2026, 12, 17, 9, 0, tzinfo=UTC)
PASTA_LLM = Path(__file__).parents[1] / "contract" / "llm"
TEXTOS = [
    "Pode fazer um vídeo sobre edição no celular?",
    "Queria ver edição no celular passo a passo",
    "Tema novo: edição no celular, por favor",
    "Ficou ótimo, parabéns!",
    "Qual câmera você usou?",
    "Muito bom o roteiro",
]


class LLMFalso:
    """Responde pelo tipo do prompt: classificação ou temas. Guarda o que foi enviado."""

    def __init__(self, classificacao: str | None = None, temas: str | None = None) -> None:
        self.classificacao = classificacao or (
            PASTA_LLM / "analise_classificacao_comentarios.json"
        ).read_text(encoding="utf-8")
        self.temas = temas or (PASTA_LLM / "analise_temas_comentarios.json").read_text(
            encoding="utf-8"
        )
        self.enviados: list[tuple[str, str]] = []

    def complete(self, system: str, user: str) -> str:
        self.enviados.append((system, user))
        return self.classificacao if "classifica" in system else self.temas


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    motor = create_sqlite_engine(tmp_path / "banco.sqlite")
    Base.metadata.create_all(motor)
    with Session(motor) as session:
        for n, texto in enumerate(TEXTOS, start=1):
            session.add(
                Comentario(
                    rede="youtube",
                    id_externo=f"Ugx-autora-{n}",
                    id_video_externo="vid01",
                    texto=texto,
                    publicado_em=AGORA,
                    curtidas=0,
                    coletado_em=AGORA,
                )
            )
        session.commit()
    yield motor
    motor.dispose()


def _contexto(engine: Engine) -> JobContext:
    fila = JobQueue(engine)
    job_id = fila.enqueue(None, KIND_ANALISAR_COMENTARIOS, None, now=AGORA)
    return JobContext(
        job_id=job_id,
        item_id=None,
        kind=KIND_ANALISAR_COMENTARIOS,
        attempts=1,
        payload=None,
        _queue=fila,
    )


def test_rf33_temas_com_mencoes(engine: Engine) -> None:
    llm = LLMFalso()
    criar_handler_analisar_comentarios(engine, lambda: llm, lambda: AGORA)(_contexto(engine))

    with Session(engine) as session:
        temas = session.scalars(select(TemaSugerido)).all()
        assert [(t.tema, t.mencoes) for t in temas] == [("edição no celular", 3)]
        assert len(temas[0].exemplos) == 3
        assert all("edição no celular" in e for e in temas[0].exemplos)


def test_rn18_so_texto_ao_llm(engine: Engine) -> None:
    llm = LLMFalso()
    criar_handler_analisar_comentarios(engine, lambda: llm, lambda: AGORA)(_contexto(engine))

    assert llm.enviados, "o LLM deveria ter sido chamado"
    for sistema, usuario in llm.enviados:
        for linha in usuario.splitlines():
            assert re.match(r"^\d+\. .+$", linha), linha  # só número e texto
        assert "Ugx" not in usuario and "autora" not in usuario
        assert "Ugx" not in sistema and "autora" not in sistema


def test_rf33_semanal_sem_novos_nao_chama_llm(engine: Engine) -> None:
    primeiro = LLMFalso()
    criar_handler_analisar_comentarios(engine, lambda: primeiro, lambda: AGORA)(_contexto(engine))

    semanal = LLMFalso()
    criar_handler_analisar_comentarios(engine, lambda: semanal, lambda: AGORA, semanal=True)(
        _contexto(engine)
    )

    assert semanal.enviados == []


def test_rf33_semanal_desligada_nao_roda(engine: Engine) -> None:
    with Session(engine) as session:
        session.add(Setting(key=SETTING_ANALISE_SEMANAL, value="desligada"))
        session.commit()
    llm = LLMFalso()
    criar_handler_analisar_comentarios(engine, lambda: llm, lambda: AGORA, semanal=True)(
        _contexto(engine)
    )
    assert llm.enviados == []


def test_rf33_resposta_invalida_vira_falha_temporaria(engine: Engine) -> None:
    llm = LLMFalso(classificacao="isto não é JSON")
    with pytest.raises(TemporaryJobError):
        criar_handler_analisar_comentarios(engine, lambda: llm, lambda: AGORA)(_contexto(engine))

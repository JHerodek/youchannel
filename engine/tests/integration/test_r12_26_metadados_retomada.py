"""R12-26: retomar o job `metadados` após queda não apaga os metadados de um item que avançou."""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from youchannel_engine import main, settings_store
from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import (
    Account,
    Item,
    ItemMetadata,
    Job,
    Publication,
    Transcript,
)
from youchannel_engine.db.session import create_sqlite_engine, database_path
from youchannel_engine.jobs.queue import JobQueue
from youchannel_engine.jobs.worker import Handler, JobContext, Worker

AGORA = datetime.now(UTC)


class LLMContado:
    """Cada chamada devolve um título diferente; nenhuma rede real é chamada."""

    def __init__(self) -> None:
        self.chamadas = 0

    def complete(self, system: str, user: str) -> str:
        self.chamadas += 1
        return json.dumps(
            {
                "title": f"Título {self.chamadas}",
                "description": "Descrição",
                "hashtags": ["#teste"],
                "tags": ["teste"],
            }
        )


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    migrate_database(tmp_path / "dados")
    banco = create_sqlite_engine(database_path(tmp_path / "dados"))
    settings_store.gravar(banco, {"review_mode": "automatico", "timezone": "America/Sao_Paulo"})
    with Session(banco) as session:
        session.add(
            Account(
                network="youtube",
                display_name="Canal",
                external_id="UC1",
                state="conectada",
                created_at=AGORA,
            )
        )
        item = Item(
            source_path="/videos/aula.mp4", file_hash="h", state="transcrito", created_at=AGORA
        )
        session.add(item)
        session.flush()
        session.add(
            Transcript(item_id=item.id, language="pt", text="texto", segments=[], created_at=AGORA)
        )
        session.commit()
    yield banco
    banco.dispose()


@pytest.fixture
def llm(monkeypatch: pytest.MonkeyPatch) -> LLMContado:
    falso = LLMContado()
    monkeypatch.setattr(main, "_cliente_do_llm", lambda _engine, _segredos: lambda: falso)
    return falso


def _handler(tmp_path: Path, engine: Engine, fila: JobQueue) -> Handler:
    settings = Settings(port=8765, session_token="t", data_dir=tmp_path / "dados")
    return main.handlers_do_pipeline(settings, engine, fila)["metadados"]


def _enfileira(engine: Engine, fila: JobQueue) -> int:
    with Session(engine) as session:
        item_id = session.scalars(select(Item.id)).one()
    return fila.enqueue(item_id, "metadados", {"networks": ["youtube"]})


def _executa_ate_antes_de_concluir(fila: JobQueue, handler: Handler) -> None:
    """Simula a queda: o handler termina, mas o motor cai antes do `complete`."""
    job = fila.claim_next()
    assert job is not None
    handler(
        JobContext(
            job_id=job.id,
            item_id=job.item_id,
            kind=job.kind,
            attempts=job.attempts,
            payload=job.payload,
            _queue=fila,
        )
    )


def _fotografia(engine: Engine) -> tuple[list[tuple[int, str]], list[tuple[str, int | None]]]:
    with Session(engine) as session:
        metadados = [(m.id, m.title) for m in session.scalars(select(ItemMetadata)).all()]
        publicacoes = [(p.state, p.metadata_id) for p in session.scalars(select(Publication)).all()]
    return metadados, publicacoes


def test_r12_26_retomada_apos_queda_mantem_metadados_e_vinculo(
    tmp_path: Path, engine: Engine, llm: LLMContado
) -> None:
    fila = JobQueue(engine)
    handler = _handler(tmp_path, engine, fila)
    job_id = _enfileira(engine, fila)
    _executa_ate_antes_de_concluir(fila, handler)
    antes = _fotografia(engine)
    assert antes[1] == [("agendado", antes[0][0][0])]

    assert fila.recover_interrupted() == 1
    assert Worker(fila, {"metadados": handler}, kinds=["metadados"]).process_next()

    assert _fotografia(engine) == antes
    assert llm.chamadas == 1
    with Session(engine) as session:
        assert session.get_one(Job, job_id).state == "concluido"
        # O encadeamento segue: os quadros são enfileirados na retomada.
        assert session.scalars(select(Job).where(Job.kind == "gerar_thumbnails")).first()


def test_r12_26_repetir_manual_regenera_sem_perder_o_vinculo(
    tmp_path: Path, engine: Engine, llm: LLMContado, monkeypatch: pytest.MonkeyPatch
) -> None:
    fila = JobQueue(engine)
    handler = _handler(tmp_path, engine, fila)
    job_id = _enfileira(engine, fila)
    enfileira = fila.enqueue

    def falha(*_args: object, **_kwargs: object) -> int:
        raise OSError("banco travado")

    # O enfileiramento dos quadros falha depois de aprovar e agendar: o job falha.
    monkeypatch.setattr(fila, "enqueue", falha)
    assert Worker(fila, {"metadados": handler}, kinds=["metadados"]).process_next()
    monkeypatch.setattr(fila, "enqueue", enfileira)
    ((metadado_id, _),) = _fotografia(engine)[0]

    fila.retry(job_id)
    assert Worker(fila, {"metadados": handler}, kinds=["metadados"]).process_next()

    assert llm.chamadas == 2
    assert _fotografia(engine) == ([(metadado_id, "Título 2")], [("agendado", metadado_id)])


def test_r12_26_item_transcrito_gera_na_primeira_execucao(
    tmp_path: Path, engine: Engine, llm: LLMContado
) -> None:
    fila = JobQueue(engine)
    handler = _handler(tmp_path, engine, fila)
    _enfileira(engine, fila)

    assert Worker(fila, {"metadados": handler}, kinds=["metadados"]).process_next()

    metadados, publicacoes = _fotografia(engine)
    assert [titulo for _, titulo in metadados] == ["Título 1"]
    assert publicacoes == [("agendado", metadados[0][0])]

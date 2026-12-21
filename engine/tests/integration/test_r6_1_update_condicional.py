"""R6-1: descarte e desconexão não sobrescrevem estado que mudou depois da leitura."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from youchannel_engine import review
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import Account, Item, Job, Publication
from youchannel_engine.db.session import create_sqlite_engine, database_path
from youchannel_engine.jobs.queue import JobQueue, JobState
from youchannel_engine.scheduler import dispatch

QUANDO = datetime(2026, 12, 17, 15, 0, tzinfo=UTC)


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    migrate_database(tmp_path)
    banco = create_sqlite_engine(database_path(tmp_path))
    yield banco
    banco.dispose()


def _semeia(engine: Engine, estado: str = "agendado") -> tuple[int, int, int]:
    """Devolve (item, conta, publicação)."""
    with Session(engine) as session:
        item = Item(source_path="a.mp4", file_hash="abc", state="aprovado", created_at=QUANDO)
        conta = Account(network="youtube", display_name="c", external_id="id", state="conectada")
        session.add_all([item, conta])
        session.flush()
        publicacao = Publication(
            item_id=item.id,
            account_id=conta.id,
            network="youtube",
            state=estado,
            scheduled_for=QUANDO,
            created_at=QUANDO,
            updated_at=QUANDO,
        )
        session.add(publicacao)
        session.commit()
        return item.id, conta.id, publicacao.id


def _grava(engine: Engine, modelo: type[Any], ident: int, estado: str) -> None:
    """Outra sessão (o worker ou o tique) muda o estado."""
    with Session(engine) as outra:
        linha = outra.get(modelo, ident)
        assert linha is not None
        linha.state = estado
        outra.commit()


def _estado(engine: Engine, modelo: type[Any], ident: int) -> str:
    with Session(engine) as session:
        linha = session.get(modelo, ident)
        assert linha is not None
        return str(linha.state)


def test_r6_1_descartar_nao_sobrescreve_publicacao_que_passou_a_publicando(
    engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    item_id, _, pid = _semeia(engine)
    original = dispatch.cancela_jobs_pendentes

    def cancela_e_perde_a_corrida(session: Session, publicacao_id: int) -> int:
        cancelados = original(session, publicacao_id)
        _grava(engine, Publication, publicacao_id, "publicando")
        return cancelados

    monkeypatch.setattr(review, "cancela_jobs_pendentes", cancela_e_perde_a_corrida)

    with Session(engine) as session, pytest.raises(review.AcaoInvalidaError):
        review.descarta(session, item_id)

    assert _estado(engine, Publication, pid) == "publicando"
    with Session(engine) as session:
        item = session.get(Item, item_id)
        assert item is not None and item.state == "aprovado"


def test_r6_1_cancelar_jobs_nao_sobrescreve_job_reservado_no_meio(engine: Engine) -> None:
    item_id, _, pid = _semeia(engine, "enfileirada")
    job_id = JobQueue(engine).enqueue(item_id, "publicar", {"publication_id": pid}, now=QUANDO)

    with Session(engine) as session:
        lido = session.scalars(select(Job).where(Job.id == job_id)).one()
        _grava(engine, Job, job_id, JobState.EM_EXECUCAO)
        with pytest.raises(dispatch.JobEmExecucaoError):
            dispatch.cancela_jobs_pendentes(session, pid)
        session.commit()
        assert lido.id == job_id

    assert _estado(engine, Job, job_id) == JobState.EM_EXECUCAO


@pytest.mark.parametrize("novo_estado", ["publicando", "enfileirada"])
def test_r6_1_desconexao_nao_sobrescreve_publicacao_que_mudou(
    engine: Engine, monkeypatch: pytest.MonkeyPatch, novo_estado: str
) -> None:
    item_id, conta_id, pid = _semeia(engine)
    job_id = JobQueue(engine).enqueue(item_id, "publicar", {"publication_id": pid}, now=QUANDO)

    with Session(engine) as session:
        original = session.scalars

        def le_e_perde_a_corrida(consulta: Any) -> Any:
            monkeypatch.setattr(session, "scalars", original)
            linhas = original(consulta).all()
            _grava(engine, Publication, pid, novo_estado)
            return SimpleNamespace(all=lambda: linhas)

        monkeypatch.setattr(session, "scalars", le_e_perde_a_corrida)
        marcadas = dispatch.marca_requer_acao_da_conta(session, conta_id)
        session.commit()

    assert marcadas == []
    assert _estado(engine, Publication, pid) == novo_estado
    # Sem transição, o job continua na fila: ele é quem resolve a publicação.
    assert _estado(engine, Job, job_id) == JobState.NA_FILA


def test_r6_1_desconexao_desfaz_a_marca_quando_o_job_esta_em_execucao(engine: Engine) -> None:
    item_id, conta_id, pid = _semeia(engine, "enfileirada")
    job_id = JobQueue(engine).enqueue(item_id, "publicar", {"publication_id": pid}, now=QUANDO)
    _grava(engine, Job, job_id, JobState.EM_EXECUCAO)

    with Session(engine) as session:
        marcadas = dispatch.marca_requer_acao_da_conta(session, conta_id)
        session.commit()

    assert marcadas == []
    assert _estado(engine, Publication, pid) == "enfileirada"
    with Session(engine) as session:
        publicacao = session.get(Publication, pid)
        assert publicacao is not None
        assert publicacao.updated_at.replace(tzinfo=UTC) == QUANDO

"""R15-04: token da Meta revogado (190) leva a conta e a publicação a `requer_acao` (FL-01).

A Meta não tem renovação no app: tentar de novo só gastaria as tentativas até `falhou`, com a
conta ainda `conectada` e sem pedido de reconexão.
"""

from __future__ import annotations

import random
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import (
    Account,
    Item,
    ItemMetadata,
    Job,
    Publication,
    PublicationAttempt,
)
from youchannel_engine.jobs.queue import JobQueue, JobState
from youchannel_engine.jobs.worker import Worker
from youchannel_engine.main import create_app
from youchannel_engine.publishers.instagram import InstagramPublisher
from youchannel_engine.scheduler.dispatch import KIND_PUBLICAR, criar_handler_publicacao

ERRO_190 = b'{"error": {"message": "Invalid OAuth access token.", "code": 190}}'


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    dados = tmp_path / "dados"
    migrate_database(dados)
    app = create_app(Settings(port=8765, session_token="t", data_dir=dados))
    yield app.state.engine
    app.state.engine.dispose()


class MetaRevogada:
    def __init__(self) -> None:
        self.pedidos = 0

    def __call__(
        self, metodo: str, url: str, cabecalhos: dict[str, str], corpo: bytes, timeout: float
    ) -> tuple[int, dict[str, str], bytes]:
        self.pedidos += 1
        return 400, {}, ERRO_190


def _cria(engine: Engine, arquivo: Path) -> tuple[int, int, int]:
    """Devolve a conta, a publicação da vez e uma outra da mesma conta, agendada para depois."""
    agora = datetime.now(UTC)
    with Session(engine) as session:
        conta = Account(
            network="instagram",
            display_name="Conta",
            external_id="1",
            state="conectada",
            created_at=agora,
        )
        item = Item(source_path=str(arquivo), file_hash="h", state="pronto")
        session.add_all([conta, item])
        session.flush()
        meta = ItemMetadata(
            item_id=item.id,
            network="instagram",
            title="T",
            description="D",
            hashtags=[],
            tags=[],
            created_at=agora,
        )
        session.add(meta)
        session.flush()
        publicacoes = [
            Publication(
                item_id=item.id,
                metadata_id=meta.id,
                account_id=conta.id,
                network="instagram",
                state=estado,
                scheduled_for=horario,
                created_at=agora,
                updated_at=agora,
            )
            for estado, horario in (("enfileirada", agora), ("agendado", agora + timedelta(days=1)))
        ]
        session.add_all(publicacoes)
        session.commit()
        return conta.id, publicacoes[0].id, publicacoes[1].id


def test_r15_04_token_revogado_leva_a_requer_acao_sem_repetir(
    engine: Engine, tmp_path: Path
) -> None:
    arquivo = tmp_path / "v.mp4"
    arquivo.write_bytes(b"abcd")
    conta, publicacao, futura = _cria(engine, arquivo)
    rede = MetaRevogada()
    fila = JobQueue(engine)
    job = fila.enqueue(None, KIND_PUBLICAR, {"publication_id": publicacao})
    handler = criar_handler_publicacao(
        engine, {"instagram": InstagramPublisher(rede)}, lambda _conta: "tok"
    )
    worker = Worker(fila, {KIND_PUBLICAR: handler}, rng=random.Random(0))

    assert worker.process_next()
    pedidos = rede.pedidos
    assert not worker.process_next(datetime.now(UTC) + timedelta(days=1))

    assert rede.pedidos == pedidos
    with Session(engine) as session:
        estado_do_job = session.get_one(Job, job)
        assert estado_do_job.state == JobState.FALHOU
        assert estado_do_job.attempts == 0
        assert session.get_one(Account, conta).state == "requer_acao"
        assert session.get_one(Publication, publicacao).state == "requer_acao"
        assert session.get_one(Publication, futura).state == "requer_acao"
        tentativa = session.scalars(select(PublicationAttempt)).one()
        assert tentativa.result == "rejeitado"
        assert "renova" not in (tentativa.error_message or "")

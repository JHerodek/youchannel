"""R16-06: token revogado (erro 190) na coleta de comentários do Instagram (RF-07, FL-01).

Usa a montagem de produção dos handlers (`handlers_do_pipeline`) com a Graph API falsa.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from youchannel_engine import main
from youchannel_engine.comments.instagram import ColetorDeComentariosInstagram
from youchannel_engine.comments.youtube import ColetorDeComentariosYouTube
from youchannel_engine.core.config import Settings
from youchannel_engine.core.segredos import SegredosEmMemoria
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import Account, Item, Job, Publication
from youchannel_engine.db.session import create_sqlite_engine, database_path
from youchannel_engine.jobs.queue import JobQueue, JobState
from youchannel_engine.jobs.worker import Worker
from youchannel_engine.publishers.instagram import InstagramPublisher

PASTA = Path(__file__).parents[1] / "contract" / "instagram"
ERRO_190 = (PASTA / "erro_token.json").read_bytes()
PAGINAS = b'{"data": [{"instagram_business_account": {"id": "ig-user-1"}}]}'
MIDIAS = (PASTA / "midias.json").read_bytes()
AGORA = datetime.now(UTC)


class Graph:
    """Responde 190 no trecho `revogado`; no restante, a conta e as mídias gravadas."""

    def __init__(self, revogado: str) -> None:
        self.revogado = revogado
        self.urls: list[str] = []

    def __call__(
        self, metodo: str, url: str, cabecalhos: dict[str, str], corpo: bytes, timeout: float
    ) -> tuple[int, dict[str, str], bytes]:
        self.urls.append(url)
        if self.revogado in url:
            return 400, {}, ERRO_190
        if "/me/accounts" in url:
            return 200, {}, PAGINAS
        if "/ig-user-1/media" in url:
            return 200, {}, MIDIAS
        raise AssertionError(f"URL sem resposta gravada: {url}")


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    dados = tmp_path / "dados"
    migrate_database(dados)
    return Settings(port=8765, session_token="t", data_dir=dados, fake_pipeline=False)


@pytest.fixture
def engine(settings: Settings) -> Iterator[Engine]:
    motor = create_sqlite_engine(database_path(settings.data_dir))
    yield motor
    motor.dispose()


def _contas(engine: Engine, com_youtube: bool) -> tuple[int, int]:
    with Session(engine) as session:
        conta = Account(network="instagram", display_name="ig", external_id="1", state="conectada")
        session.add(conta)
        if com_youtube:
            session.add(
                Account(network="youtube", display_name="yt", external_id="UC1", state="conectada")
            )
        item = Item(source_path="v.mp4", file_hash="h", state="pronto")
        session.add(item)
        session.flush()
        publicacao = Publication(
            item_id=item.id,
            account_id=conta.id,
            network="instagram",
            state="agendado",
            scheduled_for=AGORA + timedelta(days=1),
        )
        session.add(publicacao)
        session.commit()
        return conta.id, publicacao.id


def _roda(monkeypatch: pytest.MonkeyPatch, settings: Settings, engine: Engine, graph: Graph) -> Job:
    monkeypatch.setattr(
        main, "ColetorDeComentariosInstagram", lambda: ColetorDeComentariosInstagram(graph)
    )
    monkeypatch.setattr(main, "InstagramPublisher", lambda: InstagramPublisher(graph))
    segredos = SegredosEmMemoria()
    with Session(engine) as session:
        for conta in session.scalars(select(Account.id)).all():
            segredos.definir_token(conta, "tok", AGORA + timedelta(hours=1))
    fila = JobQueue(engine)
    tipos = main.handlers_do_pipeline(settings, engine, fila, segredos)
    job_id = fila.enqueue(None, "coletar_comentarios", now=AGORA)
    assert Worker(fila, tipos).process_next(AGORA)
    with Session(engine) as session:
        job = session.get(Job, job_id)
        assert job is not None
        session.expunge(job)
        return job


def _estados(engine: Engine, conta_id: int, publicacao_id: int) -> tuple[str, str]:
    with Session(engine) as session:
        conta = session.get(Account, conta_id)
        publicacao = session.get(Publication, publicacao_id)
        assert conta is not None and publicacao is not None
        return conta.state, publicacao.state


@pytest.mark.parametrize("revogado", ["/me/accounts", "/ig-user-1/media", "/comments"])
def test_rf07_r16_06_token_revogado_marca_a_conta_sem_retentar(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, engine: Engine, revogado: str
) -> None:
    conta_id, publicacao_id = _contas(engine, com_youtube=False)
    graph = Graph(revogado)

    job = _roda(monkeypatch, settings, engine, graph)

    assert _estados(engine, conta_id, publicacao_id) == ("requer_acao", "requer_acao")
    assert job.state == JobState.FALHOU
    assert job.next_run_at is None
    assert "conecte a conta de novo" in (job.error or "")
    assert sum(revogado in url for url in graph.urls) == 1


def test_rf07_r16_06_conta_marcada_mesmo_com_falha_no_youtube(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, engine: Engine
) -> None:
    conta_id, publicacao_id = _contas(engine, com_youtube=True)
    monkeypatch.setattr(
        main,
        "ColetorDeComentariosYouTube",
        lambda: ColetorDeComentariosYouTube(lambda *_: (503, {}, b"{}")),
    )

    _roda(monkeypatch, settings, engine, Graph("/me/accounts"))

    assert _estados(engine, conta_id, publicacao_id) == ("requer_acao", "requer_acao")

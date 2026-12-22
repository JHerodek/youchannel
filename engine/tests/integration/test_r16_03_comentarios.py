"""R16-03: respostas novas em conversa já coletada (RF-32), "última coleta" (RF-34) e a coleta
diária antes de conectar a conta (RF-32). Banco SQLite real; redes falsas, sem rede."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from youchannel_engine.comments.coleta import (
    KIND_COLETAR_COMENTARIOS,
    FonteDoInstagram,
    canal_do_youtube,
    criar_handler_coletar_comentarios,
)
from youchannel_engine.comments.youtube import (
    ComentarioColetado,
    ConversaColetada,
    PaginaDeComentarios,
)
from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import Account, Comentario, Job
from youchannel_engine.db.session import create_sqlite_engine, database_path
from youchannel_engine.jobs.queue import JobQueue
from youchannel_engine.jobs.rotinas import enfileira_rotinas
from youchannel_engine.jobs.worker import Handler, Worker
from youchannel_engine.main import create_app

AGORA = datetime(2026, 12, 20, 9, 0, tzinfo=UTC)
TOKEN = "token-de-teste-da-sessao"


def _comentario(identificador: str, pai: str | None = None) -> ComentarioColetado:
    return ComentarioColetado(identificador, "vid01", pai, "texto", AGORA, 0)


def _conversa(topo: str, *respostas: str) -> ConversaColetada:
    return ConversaColetada(_comentario(topo), tuple(_comentario(r, topo) for r in respostas))


class ColetorFalso:
    def __init__(self, *conversas: ConversaColetada, proxima: str | None = None):
        self._pagina = PaginaDeComentarios(conversas, proxima)
        self.chamadas: list[str | None] = []

    def pagina(
        self, token: str, canal_id: str, pagina_token: str | None = None
    ) -> PaginaDeComentarios:
        self.chamadas.append(pagina_token)
        return self._pagina


class ColetorInstagramFalso:
    def __init__(self, *conversas: ConversaColetada):
        self._pagina = PaginaDeComentarios(conversas, None)

    def videos(self, token: str, ig_user_id: str) -> list[str]:
        return ["midia-1"]

    def pagina(self, token: str, media_id: str, url: str | None = None) -> PaginaDeComentarios:
        return self._pagina


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    migrate_database(tmp_path / "dados")
    motor = create_sqlite_engine(database_path(tmp_path / "dados"))
    yield motor
    motor.dispose()


def _handler(
    engine: Engine,
    coletor: ColetorFalso,
    instagram: FonteDoInstagram | None = None,
    canal: str | None = "UC-canal",
    momento: datetime = AGORA,
) -> Handler:
    return criar_handler_coletar_comentarios(
        engine,
        coletor,
        token_de=lambda conta: "t",
        canal_de=lambda: canal,
        agora=lambda: momento,
        instagram=instagram,
    )


def _rodar(engine: Engine, handler: Handler, momento: datetime = AGORA) -> None:
    fila = JobQueue(engine)
    fila.enqueue(None, KIND_COLETAR_COMENTARIOS, None, now=momento)
    assert Worker(fila, {KIND_COLETAR_COMENTARIOS: handler}).process_next(momento)


def _ids(engine: Engine) -> set[str]:
    with Session(engine) as session:
        return set(session.scalars(select(Comentario.id_externo)).all())


def test_r16_03_youtube_grava_resposta_nova_de_conversa_ja_coletada(engine: Engine) -> None:
    _rodar(engine, _handler(engine, ColetorFalso(_conversa("T1"))))

    segunda = ColetorFalso(_conversa("T2"), _conversa("T1", "R1"), proxima="PAGINA2")
    _rodar(engine, _handler(engine, segunda))

    assert _ids(engine) == {"T1", "T2", "R1"}
    assert segunda.chamadas == [None]  # EF-Q35: continua parando no primeiro já guardado


def test_r16_03_youtube_grava_respostas_das_demais_conversas_conhecidas_da_pagina(
    engine: Engine,
) -> None:
    _rodar(engine, _handler(engine, ColetorFalso(_conversa("T2"), _conversa("T1"))))

    _rodar(engine, _handler(engine, ColetorFalso(_conversa("T2"), _conversa("T1", "R1"))))

    assert _ids(engine) == {"T1", "T2", "R1"}


def test_r16_03_instagram_grava_resposta_nova_de_conversa_ja_coletada(engine: Engine) -> None:
    def fonte(conversa: ConversaColetada) -> FonteDoInstagram:
        return FonteDoInstagram(
            ColetorInstagramFalso(conversa),  # type: ignore[arg-type]
            lambda conta: "t",
            lambda: "ig-1",
        )

    for conversa in (_conversa("I1"), _conversa("I1", "IR1")):
        _rodar(engine, _handler(engine, ColetorFalso(), fonte(conversa), canal=None))

    assert _ids(engine) == {"I1", "IR1"}


def test_r16_03_ultima_coleta_e_a_do_ultimo_job_concluido(tmp_path: Path) -> None:
    migrate_database(tmp_path / "dados")
    app = create_app(Settings(port=8765, session_token=TOKEN, data_dir=tmp_path / "dados"))
    engine = app.state.engine
    primeira = AGORA - timedelta(days=5)
    coletor = ColetorFalso(_conversa("T1"))
    _rodar(engine, _handler(engine, coletor, momento=primeira), primeira)
    _rodar(engine, _handler(engine, coletor), AGORA)  # sem novidades
    # Um job sem conta conectada não coletou nada: não conta como coleta.
    depois = AGORA + timedelta(days=1)
    _rodar(engine, _handler(engine, coletor, canal=None, momento=depois), depois)

    cliente = TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"})
    corpo = cliente.get("/api/v1/comentarios/analise").json()
    engine.dispose()

    assert datetime.fromisoformat(corpo["ultima_coleta"]) == AGORA


def _coletas(engine: Engine) -> int:
    with Session(engine) as session:
        total = session.scalar(
            select(func.count()).select_from(Job).where(Job.kind == KIND_COLETAR_COMENTARIOS)
        )
        return total or 0


def test_r16_03_rotina_coleta_assim_que_a_conta_e_conectada(engine: Engine) -> None:
    fila = JobQueue(engine)
    coletor = ColetorFalso(_conversa("T1"))
    handler = criar_handler_coletar_comentarios(
        engine,
        coletor,
        token_de=lambda conta: "t",
        canal_de=lambda: canal_do_youtube(engine),
        agora=lambda: AGORA,
    )
    worker = Worker(fila, {KIND_COLETAR_COMENTARIOS: handler}, kinds=(KIND_COLETAR_COMENTARIOS,))

    enfileira_rotinas(engine, fila, AGORA)
    assert worker.process_next(AGORA)
    enfileira_rotinas(engine, fila, AGORA + timedelta(minutes=30))
    assert _coletas(engine) == 1  # sem conta não há laço de jobs

    with Session(engine) as session:
        session.add(
            Account(network="youtube", display_name="c", external_id="UC", state="conectada")
        )
        session.commit()
    uma_hora = AGORA + timedelta(hours=1)
    enfileira_rotinas(engine, fila, uma_hora)
    assert _coletas(engine) == 2
    enfileira_rotinas(engine, fila, uma_hora)
    assert _coletas(engine) == 2  # pendente não duplica
    assert worker.process_next(uma_hora)
    assert _ids(engine) == {"T1"}

    enfileira_rotinas(engine, fila, uma_hora + timedelta(hours=23))
    assert _coletas(engine) == 2
    enfileira_rotinas(engine, fila, uma_hora + timedelta(hours=24))
    assert _coletas(engine) == 3

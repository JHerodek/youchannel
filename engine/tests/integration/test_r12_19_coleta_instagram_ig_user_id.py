"""Regressão R12-19: a coleta do Instagram usa o IG User ID de `/me/accounts`, não o ID do `/me`
guardado na conta. Usa a montagem de produção; a Graph API é falsa, sem rede."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from youchannel_engine import main
from youchannel_engine.comments.coleta import (
    KIND_COLETAR_COMENTARIOS,
    enfileira_coleta_de_comentarios,
)
from youchannel_engine.comments.instagram import ColetorDeComentariosInstagram
from youchannel_engine.core.config import Settings
from youchannel_engine.core.segredos import SegredosEmMemoria
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import Account
from youchannel_engine.db.session import create_sqlite_engine, database_path
from youchannel_engine.jobs.queue import JobQueue
from youchannel_engine.jobs.worker import JobContext
from youchannel_engine.publishers.instagram import InstagramPublisher

PASTA = Path(__file__).parents[1] / "contract" / "instagram"
ID_DO_ME = "999"  # ID do usuário da Meta, o que o main registra na conta
IG_USER_ID = "17841400000000001"  # o de contas_paginas.json


def test_r12_19_coleta_instagram_usa_ig_user_id_de_me_accounts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    urls: list[str] = []

    def graph(
        metodo: str, url: str, cabecalhos: dict[str, str], corpo: bytes, timeout: float
    ) -> tuple[int, dict[str, str], bytes]:
        urls.append(url)
        if "/me/accounts" in url:
            return 200, {}, (PASTA / "contas_paginas.json").read_bytes()
        return 200, {}, b'{"data": []}'

    monkeypatch.setattr(
        main, "ColetorDeComentariosInstagram", lambda: ColetorDeComentariosInstagram(graph)
    )
    monkeypatch.setattr(main, "InstagramPublisher", lambda: InstagramPublisher(graph))

    dados = tmp_path / "dados"
    migrate_database(dados)
    settings = Settings(port=8765, session_token="t", data_dir=dados, fake_pipeline=False)
    engine = create_sqlite_engine(database_path(dados))
    with Session(engine) as session:
        conta = Account(
            network="instagram",
            display_name="Conta de teste",
            external_id=ID_DO_ME,
            state="conectada",
        )
        session.add(conta)
        session.commit()
        conta_id = conta.id
    segredos = SegredosEmMemoria()
    segredos.definir_token(conta_id, "token-de-teste", datetime.now(UTC) + timedelta(hours=1))
    fila = JobQueue(engine)
    tipos = main.handlers_do_pipeline(settings, engine, fila, segredos)
    job_id = enfileira_coleta_de_comentarios(fila, datetime.now(UTC))

    tipos[KIND_COLETAR_COMENTARIOS](
        JobContext(
            job_id=job_id,
            item_id=None,
            kind=KIND_COLETAR_COMENTARIOS,
            attempts=1,
            payload=None,
            _queue=fila,
        )
    )
    engine.dispose()

    assert any(f"/{IG_USER_ID}/media?" in u for u in urls)
    assert not any(f"/{ID_DO_ME}/media" in u for u in urls)

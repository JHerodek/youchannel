"""Modo automático (RF-06) e a regra de não agendar sem aprovação (RN-03)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from youchannel_engine import settings_store
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import Account, Item, ItemMetadata, Publication, Transcript
from youchannel_engine.db.session import create_sqlite_engine, database_path
from youchannel_engine.pipeline.automatico import aplica_modo_automatico, proxima_hora_cheia

AGORA = datetime(2026, 12, 16, 10, 20, tzinfo=UTC)


@pytest.fixture
def engine(tmp_path: Path) -> Engine:
    migrate_database(tmp_path / "dados")
    return create_sqlite_engine(database_path(tmp_path / "dados"))


def _item_com_metadados(engine: Engine) -> int:
    with Session(engine) as session:
        item = Item(
            source_path="/videos/aula.mp4", file_hash="h", state="transcrito", created_at=AGORA
        )
        session.add(item)
        session.flush()
        session.add(
            Transcript(item_id=item.id, language="pt", text="texto", segments=[], created_at=AGORA)
        )
        session.add(
            ItemMetadata(
                item_id=item.id,
                network="youtube",
                title="Título",
                description="Descrição",
                hashtags=[],
                tags=[],
                adjusted=False,
                created_at=AGORA,
            )
        )
        session.commit()
        return item.id


def _conta_youtube(engine: Engine) -> None:
    with Session(engine) as session:
        session.add(
            Account(
                network="youtube",
                display_name="Canal",
                external_id="UC1",
                state="conectada",
                created_at=AGORA,
            )
        )
        session.commit()


def _ajusta(engine: Engine, modo: str) -> None:
    settings_store.gravar(engine, {"review_mode": modo, "timezone": "America/Sao_Paulo"})


def test_rf06_modo_automatico_sem_pico_cadastrado_agenda_na_proxima_hora_cheia(
    engine: Engine,
) -> None:
    from youchannel_engine.scheduler.peaks import gravar_janelas

    _ajusta(engine, "automatico")
    gravar_janelas(engine, "youtube", [])  # tabela vazia: sem pico, cai na hora cheia
    _conta_youtube(engine)
    item_id = _item_com_metadados(engine)

    assert aplica_modo_automatico(engine, item_id, AGORA) is True

    with Session(engine) as session:
        item = session.get(Item, item_id)
        publicacoes = session.scalars(select(Publication)).all()
    assert item is not None and item.state == "aprovado"
    assert item.scheduled_for == datetime(2026, 12, 16, 11, 0, tzinfo=UTC)
    assert len(publicacoes) == 1
    assert publicacoes[0].state == "agendado"
    assert publicacoes[0].network == "youtube"
    assert publicacoes[0].scheduled_for == datetime(2026, 12, 16, 11, 0, tzinfo=UTC)


def test_rn03_modo_revisao_nao_agenda_nada(engine: Engine) -> None:
    _ajusta(engine, "revisao")
    _conta_youtube(engine)
    item_id = _item_com_metadados(engine)

    assert aplica_modo_automatico(engine, item_id, AGORA) is False

    with Session(engine) as session:
        assert session.get(Item, item_id).state == "transcrito"  # type: ignore[union-attr]
        assert session.scalars(select(Publication)).first() is None


def test_rf06_sem_conta_conectada_o_item_fica_para_revisao(engine: Engine) -> None:
    _ajusta(engine, "automatico")
    item_id = _item_com_metadados(engine)

    assert aplica_modo_automatico(engine, item_id, AGORA) is False

    with Session(engine) as session:
        assert session.get(Item, item_id).state == "transcrito"  # type: ignore[union-attr]
        assert session.scalars(select(Publication)).first() is None


def test_proxima_hora_cheia_respeita_o_fuso_do_usuario() -> None:
    # 10:20 UTC são 07:20 em São Paulo (UTC-3, sem horário de verão); a próxima hora cheia
    # local é 08:00, que são 11:00 UTC.
    fuso = ZoneInfo("America/Sao_Paulo")
    assert proxima_hora_cheia(AGORA, fuso) == datetime(2026, 12, 16, 11, 0, tzinfo=UTC)


def test_rf11_modo_automatico_agenda_no_proximo_pico_da_rede(engine: Engine) -> None:
    from youchannel_engine.scheduler.peaks import Janela, gravar_janelas

    _ajusta(engine, "automatico")
    _conta_youtube(engine)
    item_id = _item_com_metadados(engine)
    gravar_janelas(engine, "youtube", [Janela(dia=6, inicio=10, fim=11)])  # domingo 10:00
    # Segunda 2026-12-21 20:00 em São Paulo (23:00 UTC).
    segunda_20h = datetime(2026, 12, 21, 23, 0, tzinfo=UTC)

    assert aplica_modo_automatico(engine, item_id, segunda_20h) is True

    domingo_10h = datetime(2026, 12, 27, 13, 0, tzinfo=UTC)  # domingo 10:00 em São Paulo
    with Session(engine) as session:
        item = session.get(Item, item_id)
        publicacao = session.scalars(select(Publication)).one()
    assert item is not None and item.scheduled_for == domingo_10h
    assert publicacao.scheduled_for == domingo_10h

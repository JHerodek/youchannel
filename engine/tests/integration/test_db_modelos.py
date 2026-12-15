"""Modelos de dados e migração `0002_modelos_dados` (F2-1-T01, EF seção 10)."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator, Sequence
from contextlib import closing
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from sqlalchemy import Engine, select
from sqlalchemy.exc import IntegrityError, StatementError
from sqlalchemy.orm import Session

from youchannel_engine.db.migrate import _alembic_config, migrate_database
from youchannel_engine.db.models import Base, CrosspostRule, Item, Job, PeakHour
from youchannel_engine.db.session import create_sqlite_engine, database_path
from youchannel_engine.jobs.queue import JobQueue

REVISAO_ANTERIOR = "0001_esquema_inicial"
BRASILIA = timezone(timedelta(hours=-3))
MOMENTO_UTC = datetime(2026, 12, 15, 10, 0, tzinfo=UTC)


def _consulta(db: Path, sql: str) -> list[tuple[Any, ...]]:
    with closing(sqlite3.connect(db)) as conn:
        return list(conn.execute(sql).fetchall())


def _tabelas(db: Path) -> set[str]:
    return {str(linha[0]) for linha in _consulta(db, "SELECT name FROM sqlite_master")}


def _colunas(db: Path, tabela: str) -> set[str]:
    return {str(linha[1]) for linha in _consulta(db, f"PRAGMA table_info({tabela})")}


def _item(momento: datetime = MOMENTO_UTC) -> Item:
    return Item(source_path="a.mp4", file_hash="abc", state="importado", created_at=momento)


def _ignora_tabela_meta(objeto: Any, nome: str, tipo: str, refletido: bool, comparado: Any) -> bool:
    # `meta` vem da 0001 e não é modelo: a comparação ignora essa tabela.
    return not (tipo == "table" and nome == "meta")


@pytest.fixture
def banco(tmp_path: Path) -> Path:
    migrate_database(tmp_path / "dados")
    return database_path(tmp_path / "dados")


@pytest.fixture
def engine(banco: Path) -> Iterator[Engine]:
    eng = create_sqlite_engine(banco)
    yield eng
    eng.dispose()


def test_rn09_datas_utc(engine: Engine, banco: Path) -> None:
    with Session(engine) as session:
        item = _item(momento=datetime(2026, 12, 15, 7, 0, tzinfo=BRASILIA))
        session.add(item)
        session.commit()
        item_id = item.id

    # O banco guarda o instante em UTC, sem fuso.
    assert _consulta(banco, "SELECT created_at FROM items") == [("2026-12-15 10:00:00.000000",)]

    with Session(engine) as session:
        lido = session.get(Item, item_id)
        assert lido is not None
        assert lido.created_at == MOMENTO_UTC
        assert lido.created_at.utcoffset() == timedelta(0)


def test_rn09_rejeita_data_sem_fuso(engine: Engine) -> None:
    with Session(engine) as session:
        session.add(_item(momento=datetime(2026, 12, 15, 10, 0)))
        with pytest.raises(StatementError, match="RN-09"):
            session.commit()
        session.rollback()


def test_rn09_upgrade_e_downgrade_dos_modelos(banco: Path) -> None:
    config = _alembic_config(banco, None)

    command.downgrade(config, REVISAO_ANTERIOR)
    tabelas = _tabelas(banco)
    assert "meta" in tabelas
    assert {"items", "jobs", "accounts", "publications", "peak_hours"}.isdisjoint(tabelas)

    command.upgrade(config, "head")
    assert {"items", "jobs", "accounts", "publications", "peak_hours"} <= _tabelas(banco)


def test_rn09_modelos_batem_com_migracao(engine: Engine) -> None:
    with engine.connect() as conn:
        contexto = MigrationContext.configure(
            conn,
            opts={"compare_type": True, "include_object": _ignora_tabela_meta},
        )
        diferencas = compare_metadata(contexto, Base.metadata)

    assert diferencas == []


def test_rn08_conta_sem_token(banco: Path) -> None:
    colunas = _colunas(banco, "accounts")

    assert colunas == {
        "id",
        "network",
        "display_name",
        "external_id",
        "state",
        "created_at",
    }


def test_rf02_progresso_entre_0_e_100(engine: Engine) -> None:
    with Session(engine) as session:
        item = _item()
        session.add(item)
        session.flush()
        session.add(Job(item_id=item.id, kind="transcrever", state="na_fila", progress=101))
        with pytest.raises(IntegrityError, match="ck_jobs_progress_range"):
            session.commit()
        session.rollback()


def test_rf02_apagar_item_apaga_jobs(engine: Engine) -> None:
    # Só funciona se o PRAGMA foreign_keys estiver ligado na conexão (session.py).
    with Session(engine) as session:
        item = _item()
        session.add(item)
        session.flush()
        session.add(Job(item_id=item.id, kind="transcrever", state="na_fila", progress=0))
        session.commit()

        session.delete(item)
        session.commit()

        assert session.scalars(select(Job)).all() == []


def test_rn10_intervalo_do_cross_posting_nao_negativo(engine: Engine) -> None:
    with Session(engine) as session:
        session.add(CrosspostRule(name="sem intervalo", networks=["youtube"], interval_minutes=-1))
        with pytest.raises(IntegrityError, match="ck_crosspost_rules_interval_non_negative"):
            session.commit()
        session.rollback()


def test_rf11_horario_de_pico_sem_duplicidade_e_com_faixa(engine: Engine) -> None:
    with Session(engine) as session:
        session.add(PeakHour(network="instagram", weekday=1, hour=19))
        session.commit()

    with Session(engine) as session:
        session.add(PeakHour(network="instagram", weekday=1, hour=19))
        # O SQLite não põe o nome de restrições UNIQUE na mensagem; põe as colunas.
        with pytest.raises(IntegrityError, match="UNIQUE constraint failed: peak_hours"):
            session.commit()
        session.rollback()

    with Session(engine) as session:
        session.add(PeakHour(network="instagram", weekday=7, hour=19))
        with pytest.raises(IntegrityError, match="ck_peak_hours_weekday_range"):
            session.commit()
        session.rollback()


def test_rf02_tabelas_da_fila_e_do_banco(banco: Path) -> None:
    esperadas: Sequence[str] = (
        "items",
        "transcripts",
        "derivatives",
        "item_metadata",
        "accounts",
        "publications",
        "publication_attempts",
        "jobs",
        "settings",
        "peak_hours",
        "crosspost_rules",
    )

    assert set(esperadas) <= _tabelas(banco)


def test_rf01_downgrade_da_0003_apaga_jobs_de_importacao(banco: Path, engine: Engine) -> None:
    JobQueue(engine).enqueue(
        None, "importar", payload={"paths": ["/videos/a.mp4"]}, now=MOMENTO_UTC
    )
    config = _alembic_config(banco, None)

    command.downgrade(config, "0002_modelos_dados")

    with closing(sqlite3.connect(banco)) as conn:
        assert conn.execute("SELECT COUNT(*) FROM jobs").fetchone() == (0,)
        colunas = {linha[1]: linha for linha in conn.execute("PRAGMA table_info(jobs)")}
    assert "payload" not in colunas
    assert colunas["item_id"][3] == 1  # NOT NULL de novo

    command.upgrade(config, "head")
    assert "payload" in _colunas(banco, "jobs")

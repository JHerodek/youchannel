"""Semente de publicação do modo de teste (F3-3-T03): uma vez só, e longe do horário de envio."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import func, select

from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import Publication
from youchannel_engine.db.session import create_sqlite_engine, database_path
from youchannel_engine.publishers.falso import semear_publicacao_de_teste

AGORA = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)


def test_rf13_semente_de_teste_so_uma_vez_e_no_futuro(tmp_path: Path) -> None:
    migrate_database(tmp_path / "dados")
    engine = create_sqlite_engine(database_path(tmp_path / "dados"))
    try:
        semear_publicacao_de_teste(engine, AGORA)
        semear_publicacao_de_teste(engine, AGORA)

        with engine.connect() as conexao:
            total = conexao.execute(select(func.count()).select_from(Publication)).scalar_one()
            linha = conexao.execute(select(Publication.state, Publication.scheduled_for)).one()
        assert total == 1
        assert linha.state == "agendado"
        assert linha.scheduled_for == AGORA + timedelta(days=3)
    finally:
        engine.dispose()

"""Banco SQLite, cópias de segurança e migrações Alembic (RP-04)."""

from __future__ import annotations

import shutil
import sqlite3
from collections.abc import Sequence
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from alembic import command
from alembic.script import ScriptDirectory

from youchannel_engine import __version__
from youchannel_engine.db.backup import backups_dir, create_backup, prune_backups
from youchannel_engine.db.migrate import (
    ENGINE_ROOT,
    MigrationError,
    _alembic_config,
    migrate_database,
)
from youchannel_engine.db.session import database_path

MIGRATIONS = ENGINE_ROOT / "migrations"


def _cabeca_atual() -> str:
    # As revisões de teste partem da cabeça atual, lida das próprias migrações do projeto.
    script = ScriptDirectory.from_config(_alembic_config(Path("unused.sqlite3"), None))
    cabeca = script.get_current_head()
    assert cabeca is not None
    return cabeca


REVISAO_ATUAL = _cabeca_atual()
MOMENTO = datetime(2026, 12, 15, 10, 0, tzinfo=UTC)


def _consulta(db: Path, sql: str) -> list[tuple[object, ...]]:
    with closing(sqlite3.connect(db)) as conn:
        return list(conn.execute(sql).fetchall())


def _executa(db: Path, sql: str, params: Sequence[object] = ()) -> None:
    with closing(sqlite3.connect(db)) as conn:
        conn.execute(sql, params)
        conn.commit()


def _revisao(db: Path) -> str | None:
    linhas = _consulta(db, "SELECT version_num FROM alembic_version")
    return str(linhas[0][0]) if linhas else None


def _tabelas(db: Path) -> set[str]:
    return {str(linha[0]) for linha in _consulta(db, "SELECT name FROM sqlite_master")}


def _migracao_extra(tmp_path: Path, nome: str, corpo_upgrade: str) -> Path:
    """Cópia das migrações do projeto com uma revisão a mais, sobre a inicial."""
    destino = tmp_path / "migrations"
    shutil.copytree(MIGRATIONS, destino, ignore=shutil.ignore_patterns("__pycache__"))
    (destino / "versions" / f"{nome}.py").write_text(
        f'''"""Revisão de teste."""

from alembic import op
import sqlalchemy as sa

revision = "{nome}"
down_revision = "{REVISAO_ATUAL}"
branch_labels = None
depends_on = None


def upgrade() -> None:
{corpo_upgrade}


def downgrade() -> None:
    pass
''',
        encoding="utf-8",
    )
    return destino


CRIA_TABELA_TESTE = '    op.create_table("teste", sa.Column("id", sa.Integer(), primary_key=True))'
CRIA_E_FALHA = (
    '    op.create_table("falha", sa.Column("id", sa.Integer(), primary_key=True))\n'
    '    raise RuntimeError("falha simulada")'
)


def test_rp04_backup_antes_de_migrar(tmp_path: Path) -> None:
    dados = tmp_path / "dados"
    migrate_database(dados)
    db = database_path(dados)
    assert not backups_dir(dados).exists()
    _executa(db, "INSERT INTO meta (chave, valor) VALUES (?, ?)", ("marca", "antes"))

    migrate_database(
        dados,
        script_location=_migracao_extra(tmp_path, "0002_teste", CRIA_TABELA_TESTE),
        now=MOMENTO,
    )

    copias = sorted(backups_dir(dados).glob("youchannel-*.sqlite3"))
    assert len(copias) == 1
    assert f"v{__version__}" in copias[0].name
    assert "20261215" in copias[0].name
    assert _revisao(copias[0]) == REVISAO_ATUAL
    assert "teste" not in _tabelas(copias[0])
    assert _revisao(db) == "0002_teste"
    assert "teste" in _tabelas(db)


def test_rp04_restaura_em_falha(tmp_path: Path) -> None:
    dados = tmp_path / "dados"
    migrate_database(dados)
    db = database_path(dados)
    _executa(db, "INSERT INTO meta (chave, valor) VALUES (?, ?)", ("marca", "antes"))

    with pytest.raises(MigrationError, match="falha simulada"):
        migrate_database(
            dados,
            script_location=_migracao_extra(tmp_path, "0002_falha", CRIA_E_FALHA),
            now=MOMENTO,
        )

    assert _revisao(db) == REVISAO_ATUAL
    assert "falha" not in _tabelas(db)
    assert _consulta(db, "SELECT valor FROM meta WHERE chave = 'marca'") == [("antes",)]


def test_rp04_mantem_5_copias(tmp_path: Path) -> None:
    dados = tmp_path / "dados"
    migrate_database(dados)
    db = database_path(dados)
    criadas = [
        create_backup(db, dados, "0.1.0", now=MOMENTO + timedelta(minutes=i)) for i in range(7)
    ]

    removidas = prune_backups(dados)

    restantes = sorted(backups_dir(dados).glob("youchannel-*.sqlite3"))
    assert removidas == criadas[:2]
    assert restantes == criadas[2:]


def test_rp04_banco_atualizado_nao_gera_copia(tmp_path: Path) -> None:
    dados = tmp_path / "dados"
    migrate_database(dados)

    migrate_database(dados)

    assert not backups_dir(dados).exists()


def test_rp04_upgrade_e_downgrade_da_inicial(tmp_path: Path) -> None:
    dados = tmp_path / "dados"
    migrate_database(dados)
    db = database_path(dados)
    config = _alembic_config(db, None)
    assert "meta" in _tabelas(db)

    command.downgrade(config, "base")
    assert "meta" not in _tabelas(db)

    command.upgrade(config, "head")
    assert "meta" in _tabelas(db)
    assert _revisao(db) == REVISAO_ATUAL


def _colunas(db: Path, tabela: str) -> set[str]:
    return {str(linha[1]) for linha in _consulta(db, f"PRAGMA table_info({tabela})")}


def test_rf05_migracao_da_aprovacao_vai_e_volta(tmp_path: Path) -> None:
    dados = tmp_path / "dados"
    migrate_database(dados)
    db = database_path(dados)
    config = _alembic_config(db, None)
    assert {"approved_at", "scheduled_for"} <= _colunas(db, "items")

    command.downgrade(config, "0005_sessao_upload")
    assert {"approved_at", "scheduled_for"}.isdisjoint(_colunas(db, "items"))

    command.upgrade(config, "head")
    assert {"approved_at", "scheduled_for"} <= _colunas(db, "items")

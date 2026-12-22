"""R18-01: queda no meio da migração não pode deixar o banco meio migrado (RP-04)."""

from __future__ import annotations

import os
import shutil
import sqlite3
import subprocess
import sys
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from alembic.script import ScriptDirectory

from youchannel_engine.db.backup import backups_dir, create_backup
from youchannel_engine.db.migrate import (
    ENGINE_ROOT,
    MigrationError,
    _alembic_config,
    migrate_database,
)
from youchannel_engine.db.session import database_path

MOMENTO = datetime(2026, 12, 15, 10, 0, tzinfo=UTC)
VARIAVEL_QUEDA = "YOUCHANNEL_TEST_CRASH"


def _cabeca() -> str:
    script = ScriptDirectory.from_config(_alembic_config(Path("unused.sqlite3"), None))
    cabeca = script.get_current_head()
    assert cabeca is not None
    return cabeca


def _migracao_extra(tmp_path: Path) -> Path:
    """Revisão de teste com vários DDL e um ponto de queda (processo morto) no meio."""
    destino = tmp_path / "migrations"
    shutil.copytree(
        ENGINE_ROOT / "migrations", destino, ignore=shutil.ignore_patterns("__pycache__")
    )
    (destino / "versions" / "9999_teste.py").write_text(
        f'''"""Revisão de teste."""

import os

import sqlalchemy as sa
from alembic import op

revision = "9999_teste"
down_revision = "{_cabeca()}"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table("nova", sa.Column("id", sa.Integer(), primary_key=True))
    op.add_column("meta", sa.Column("extra", sa.Text()))
    with op.batch_alter_table("meta", recreate="always") as lote:
        lote.add_column(sa.Column("outra", sa.Text()))
    if os.environ.get("{VARIAVEL_QUEDA}") == "exit":
        os._exit(77)
    if os.environ.get("{VARIAVEL_QUEDA}") == "raise":
        raise RuntimeError("falha simulada")
    op.create_table("segunda", sa.Column("id", sa.Integer(), primary_key=True))


def downgrade() -> None:
    pass
''',
        encoding="utf-8",
    )
    return destino


def _consulta(db: Path, sql: str) -> list[tuple[object, ...]]:
    with closing(sqlite3.connect(db)) as conn:
        return list(conn.execute(sql).fetchall())


def _tabelas(db: Path) -> set[str]:
    return {str(linha[0]) for linha in _consulta(db, "SELECT name FROM sqlite_master")}


def _derruba_no_meio(dados: Path, script_location: Path) -> None:
    """Migra em outro processo, que morre sem chance de tratar o erro."""
    codigo = (
        "import sys; from pathlib import Path; "
        "from youchannel_engine.db.migrate import migrate_database; "
        "migrate_database(Path(sys.argv[1]), script_location=Path(sys.argv[2]))"
    )
    resultado = subprocess.run(
        [sys.executable, "-c", codigo, str(dados), str(script_location)],
        env={**os.environ, VARIAVEL_QUEDA: "exit"},
        capture_output=True,
        timeout=120,
    )
    assert resultado.returncode == 77, resultado.stderr.decode(errors="replace")


def test_rp04_queda_no_meio_nao_deixa_banco_meio_migrado(tmp_path: Path) -> None:
    dados = tmp_path / "dados"
    migrate_database(dados)
    db = database_path(dados)
    antes = _consulta(db, "SELECT sql FROM sqlite_master ORDER BY name")
    migracoes = _migracao_extra(tmp_path)

    _derruba_no_meio(dados, migracoes)

    assert _consulta(db, "SELECT sql FROM sqlite_master ORDER BY name") == antes
    assert _consulta(db, "SELECT version_num FROM alembic_version") == [(_cabeca(),)]
    copias = sorted(backups_dir(dados).glob("youchannel-*.sqlite3"))

    migrate_database(dados, script_location=migracoes)

    assert {"nova", "segunda"} <= _tabelas(db)
    assert _consulta(db, "SELECT version_num FROM alembic_version") == [("9999_teste",)]
    assert set(copias) <= set(backups_dir(dados).glob("youchannel-*.sqlite3"))


def test_rp04_queda_na_primeira_instalacao_permite_subir_de_novo(tmp_path: Path) -> None:
    dados = tmp_path / "dados"
    migracoes = _migracao_extra(tmp_path)

    _derruba_no_meio(dados, migracoes)
    migrate_database(dados, script_location=migracoes)

    assert {"nova", "segunda"} <= _tabelas(database_path(dados))


@pytest.mark.parametrize("modo", ["raise", "exit"])
def test_rp04_migracao_que_falha_nao_rotaciona_copias(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, modo: str
) -> None:
    dados = tmp_path / "dados"
    migrate_database(dados)
    db = database_path(dados)
    boas = [create_backup(db, dados, "0.1.0", now=MOMENTO + timedelta(minutes=i)) for i in range(5)]
    migracoes = _migracao_extra(tmp_path)

    if modo == "exit":
        _derruba_no_meio(dados, migracoes)
    else:
        monkeypatch.setenv(VARIAVEL_QUEDA, "raise")
        with pytest.raises(MigrationError, match="falha simulada"):
            migrate_database(dados, script_location=migracoes)

    assert all(copia.exists() for copia in boas)

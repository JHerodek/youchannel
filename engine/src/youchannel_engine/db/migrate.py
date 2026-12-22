"""Aplicação das migrações Alembic com cópia de segurança e restauração (RP-04)."""

from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory

from youchannel_engine import __version__
from youchannel_engine.db.backup import create_backup, prune_backups, restore_backup
from youchannel_engine.db.session import create_sqlite_engine, database_path


def engine_root() -> Path:
    """Pasta com `alembic.ini` e `migrations/`.

    No código-fonte é `engine/`. Empacotado com PyInstaller (onedir), é a pasta de
    recursos do bundle (RP-03).
    """
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS)  # type: ignore[attr-defined]
    return Path(__file__).resolve().parents[3]


ENGINE_ROOT = engine_root()


class MigrationError(RuntimeError):
    """A migração falhou. Quando havia banco anterior, ele foi restaurado da cópia."""


def _alembic_config(db_path: Path, script_location: Path | None) -> Config:
    config = Config(str(engine_root() / "alembic.ini"))
    if script_location is not None:
        # Escapa "%" porque o configparser do Alembic interpola valores.
        config.set_main_option("script_location", str(script_location).replace("%", "%%"))
    # A URL vai por atributo, não por opção, para não sofrer interpolação do configparser.
    config.attributes["url"] = f"sqlite:///{db_path.as_posix()}"
    return config


def _has_pending(db_path: Path, script: ScriptDirectory) -> bool:
    engine = create_sqlite_engine(db_path)
    try:
        with engine.connect() as connection:
            current = set(MigrationContext.configure(connection).get_current_heads())
    finally:
        engine.dispose()
    return current != set(script.get_heads())


def migrate_database(
    data_dir: Path,
    *,
    script_location: Path | None = None,
    version: str = __version__,
    now: datetime | None = None,
) -> None:
    """Leva o banco de `data_dir` até a última revisão.

    Se houver migração pendente e um banco anterior, faz uma cópia antes. Se a
    migração falhar, restaura a cópia e levanta `MigrationError`.
    """
    data_dir.mkdir(parents=True, exist_ok=True)
    db_path = database_path(data_dir)
    config = _alembic_config(db_path, script_location)
    script = ScriptDirectory.from_config(config)

    # Banco inexistente: precisa ser criado. Só consulta o arquivo se ele já existir,
    # porque conectar ao SQLite cria o arquivo.
    pending = not db_path.exists() or _has_pending(db_path, script)
    if not pending:
        return

    backup = create_backup(db_path, data_dir, version, now) if db_path.exists() else None

    try:
        command.upgrade(config, "head")
    except Exception as exc:
        if backup is not None:
            restore_backup(backup, db_path)
        raise MigrationError(f"falha ao migrar o banco {db_path}: {exc}") from exc

    # Só depois do sucesso: tentativas que falham não podem empurrar para fora a cópia boa.
    if backup is not None:
        prune_backups(data_dir)

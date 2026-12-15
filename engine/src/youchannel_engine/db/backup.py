"""Cópias de segurança do SQLite antes de migrar (RP-04).

As cópias usam a API de backup do próprio SQLite, que é consistente mesmo com
conexões abertas. Ficam em `backups/` com data e versão no nome; só as 5 mais
recentes são mantidas.
"""

from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

BACKUP_DIRNAME = "backups"
BACKUP_GLOB = "youchannel-*.sqlite3"
BACKUPS_TO_KEEP = 5


def backups_dir(data_dir: Path) -> Path:
    return data_dir / BACKUP_DIRNAME


def copy_database(source: Path, destination: Path) -> None:
    with closing(sqlite3.connect(source)) as src, closing(sqlite3.connect(destination)) as dst:
        src.backup(dst)


def create_backup(db_path: Path, data_dir: Path, version: str, now: datetime | None = None) -> Path:
    """Copia o banco para `backups/` e devolve o caminho da cópia."""
    moment = now or datetime.now(UTC)
    folder = backups_dir(data_dir)
    folder.mkdir(parents=True, exist_ok=True)
    stamp = moment.strftime("%Y%m%d-%H%M%S%f")
    target = folder / f"youchannel-{stamp}-v{version}.sqlite3"
    copy_database(db_path, target)
    return target


def prune_backups(data_dir: Path, keep: int = BACKUPS_TO_KEEP) -> list[Path]:
    """Remove as cópias mais antigas, mantendo as `keep` últimas. Devolve as removidas."""
    folder = backups_dir(data_dir)
    if not folder.is_dir():
        return []
    # O nome começa pela data, então a ordem alfabética é a cronológica.
    ordered = sorted(folder.glob(BACKUP_GLOB))
    old = ordered[: max(len(ordered) - keep, 0)]
    for path in old:
        path.unlink()
    return old


def restore_backup(backup: Path, db_path: Path) -> None:
    """Sobrescreve o banco com a cópia de segurança."""
    copy_database(backup, db_path)

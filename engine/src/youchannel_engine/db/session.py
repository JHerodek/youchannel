"""Caminho do arquivo SQLite e criação do engine SQLAlchemy."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from sqlalchemy import Engine, create_engine, event

DB_FILENAME = "youchannel.sqlite3"


def database_path(data_dir: Path) -> Path:
    return data_dir / DB_FILENAME


def create_sqlite_engine(db_path: Path) -> Engine:
    # Caminhos com barras ("/") funcionam no Windows e no Linux.
    engine = create_engine(f"sqlite:///{db_path.as_posix()}")

    # O SQLite só aplica chaves estrangeiras (e as cascatas) com este PRAGMA por conexão.
    @event.listens_for(engine, "connect")
    def _enable_foreign_keys(dbapi_connection: sqlite3.Connection, _record: object) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    return engine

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
    # Os workers são threads: a conexão pode mudar de thread. O timeout espera o lock do
    # SQLite em vez de falhar com "database is locked" durante uma escrita concorrente.
    engine = create_engine(
        f"sqlite:///{db_path.as_posix()}",
        connect_args={"check_same_thread": False, "timeout": 30},
        # Parâmetros das consultas trazem texto do usuário: fora das exceções e dos logs.
        hide_parameters=True,
    )

    # O SQLite só aplica chaves estrangeiras (e as cascatas) com este PRAGMA por conexão.
    @event.listens_for(engine, "connect")
    def _enable_foreign_keys(dbapi_connection: sqlite3.Connection, _record: object) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    return engine

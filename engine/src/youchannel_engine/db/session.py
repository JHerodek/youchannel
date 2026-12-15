"""Caminho do arquivo SQLite e criação do engine SQLAlchemy."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import Engine, create_engine

DB_FILENAME = "youchannel.sqlite3"


def database_path(data_dir: Path) -> Path:
    return data_dir / DB_FILENAME


def create_sqlite_engine(db_path: Path) -> Engine:
    # Caminhos com barras ("/") funcionam no Windows e no Linux.
    return create_engine(f"sqlite:///{db_path.as_posix()}")

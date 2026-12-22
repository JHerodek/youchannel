"""Ambiente do Alembic: usa a URL recebida em `config.attributes["url"]`."""

import sqlite3

from alembic import context
from sqlalchemy import Connection, create_engine, event, pool

config = context.config
target_metadata = None


def run_migrations() -> None:
    url = str(config.attributes["url"])
    connectable = create_engine(url, poolclass=pool.NullPool)

    # O sqlite3 do Python não abre transação antes de DDL: cada comando seria gravado
    # na hora e uma queda deixaria o banco meio migrado. Desliga o controle do driver
    # e emite o BEGIN aqui, para as migrações e a revisão valerem juntas ou nada.
    @event.listens_for(connectable, "connect")
    def _disable_driver_transactions(dbapi_connection: sqlite3.Connection, _record: object) -> None:
        dbapi_connection.isolation_level = None

    @event.listens_for(connectable, "begin")
    def _begin(connection: Connection) -> None:
        connection.exec_driver_sql("BEGIN")

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_as_batch=True,
            transactional_ddl=True,
        )
        with context.begin_transaction():
            context.run_migrations()
    connectable.dispose()


run_migrations()

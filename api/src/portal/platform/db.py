from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import Connection, Engine, create_engine, text

from portal.platform.actor import Actor

_SET_CONTEXT = text("EXEC sp_set_session_context @key = :key, @value = :value")


def build_engine(database_url: str) -> Engine:
    return create_engine(database_url, pool_pre_ping=True)


def _set_context(connection: Connection, key: str, value: str | None) -> None:
    connection.execute(_SET_CONTEXT, {"key": key, "value": value})


@contextmanager
def unit_of_work(engine: Engine, actor: Actor) -> Iterator[Connection]:
    with engine.connect() as connection:
        try:
            with connection.begin():
                _set_context(connection, "actor_kind", actor.kind)
                _set_context(connection, "supplier_id", str(actor.supplier_id) if actor.supplier_id else None)
                yield connection
        finally:
            # Session context belongs to the connection, so it survives rollback and pool reuse.
            _set_context(connection, "actor_kind", None)
            _set_context(connection, "supplier_id", None)
            connection.commit()

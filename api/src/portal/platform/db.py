"""Acceso a la base de datos y "unidad de trabajo".

Una unidad de trabajo es un bloque de operaciones que se guardan juntas o no se guarda ninguna:
si algo falla a la mitad, todo se deshace (rollback).
"""

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import Connection, Engine, create_engine, text

from portal.platform.actor import Actor

# sp_set_session_context guarda un valor en la conexión. La política de seguridad por fila
# (ver migrations/001_init.sql) lo lee con SESSION_CONTEXT() para decidir qué filas se ven.
_SET_CONTEXT = text("EXEC sp_set_session_context @key = :key, @value = :value")


def build_engine(database_url: str) -> Engine:
    # El engine administra un grupo (pool) de conexiones que se reutilizan entre peticiones.
    # pool_pre_ping prueba cada conexión antes de usarla, por si la base la cerró.
    return create_engine(database_url, pool_pre_ping=True)


def _set_context(connection: Connection, key: str, value: str | None) -> None:
    connection.execute(_SET_CONTEXT, {"key": key, "value": value})


@contextmanager
def unit_of_work(engine: Engine, actor: Actor) -> Iterator[Connection]:
    """Abre una conexión, la "etiqueta" con el actor y la entrega para trabajar.

    Uso:  with unit_of_work(engine, actor) as connection: ...
    Al salir del bloque sin error se confirma (commit); con error se deshace (rollback).
    """
    with engine.connect() as connection:
        try:
            with connection.begin():
                # 1) Etiquetamos la conexión: la base ahora sabe quién pregunta.
                _set_context(connection, "actor_kind", actor.kind)
                _set_context(connection, "supplier_id", str(actor.supplier_id) if actor.supplier_id else None)
                yield connection
        finally:
            # 2) Limpiamos la etiqueta SIEMPRE. El contexto pertenece a la conexión, no a la
            # transacción: sobrevive al rollback y la conexión vuelve al pool. Si no lo borráramos,
            # la siguiente petición (de otro proveedor) heredaría la identidad de esta.
            _set_context(connection, "actor_kind", None)
            _set_context(connection, "supplier_id", None)
            connection.commit()

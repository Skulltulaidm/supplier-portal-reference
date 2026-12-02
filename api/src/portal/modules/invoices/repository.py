"""Repositorio de facturas: aquí vive todo el SQL.

El resto del código no escribe SQL; pide cosas a este archivo. Si cambia una columna o la base,
solo se toca aquí.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

from sqlalchemy import Connection, Engine, Row, text
from sqlalchemy.exc import IntegrityError

from portal.modules.invoices.domain import (
    ConcurrentModification,
    DuplicateInvoice,
    Invoice,
    InvoiceStatus,
    ScanStatus,
)
from portal.modules.invoices.ports import InvoiceUnitOfWork, StoredRequest
from portal.platform.actor import Actor
from portal.platform.db import unit_of_work

# Códigos de error de SQL Server cuando se viola una restricción UNIQUE.
UNIQUE_VIOLATION_CODES = (2601, 2627)
COLUMNS = "id, supplier_id, sat_uuid, total, currency, status, scan_status, blob_name, version, created_at"

# Nota sobre seguridad: todas las consultas usan parámetros (:nombre) y nunca arman el SQL
# pegando texto del usuario. Así se evita la inyección SQL.
# Nota sobre seguridad por fila: ninguna consulta filtra por proveedor; la base lo hace sola
# según el actor con que se abrió la conexión (ver platform/db.py).


def _to_invoice(row: Row) -> Invoice:
    """Convierte una fila de la base en un objeto Invoice del dominio."""
    return Invoice(
        id=UUID(str(row.id)),
        supplier_id=UUID(str(row.supplier_id)),
        sat_uuid=UUID(str(row.sat_uuid)),
        total=row.total,
        currency=row.currency,
        status=InvoiceStatus(row.status),
        scan_status=ScanStatus(row.scan_status),
        blob_name=row.blob_name,
        version=row.version,
        created_at=row.created_at,
    )


class SqlInvoiceRepository:
    def __init__(self, connection: Connection) -> None:
        self._connection = connection

    def add(self, invoice: Invoice) -> Invoice:
        try:
            # OUTPUT INSERTED.* devuelve la fila recién creada (con el id que asignó la base)
            # en la misma instrucción, sin una segunda consulta.
            row = self._connection.execute(
                text(
                    f"INSERT INTO dbo.invoice (supplier_id, sat_uuid, total, currency, status, scan_status, blob_name) "
                    f"OUTPUT INSERTED.id, INSERTED.supplier_id, INSERTED.sat_uuid, INSERTED.total, INSERTED.currency, "
                    f"INSERTED.status, INSERTED.scan_status, INSERTED.blob_name, INSERTED.version, INSERTED.created_at "
                    f"VALUES (:supplier_id, :sat_uuid, :total, :currency, :status, :scan_status, :blob_name)"
                ),
                {
                    "supplier_id": str(invoice.supplier_id),
                    "sat_uuid": str(invoice.sat_uuid),
                    "total": invoice.total,
                    "currency": invoice.currency,
                    "status": invoice.status.value,
                    "scan_status": invoice.scan_status.value,
                    "blob_name": invoice.blob_name,
                },
            ).one()
        except IntegrityError as error:
            # Si el UUID del SAT ya existe, la base lo rechaza: lo traducimos a un error de negocio.
            if error.orig.args[0] in UNIQUE_VIOLATION_CODES:
                raise DuplicateInvoice from error
            raise
        return _to_invoice(row)

    def get(self, invoice_id: UUID) -> Invoice | None:
        # Si la factura es de otro proveedor, la base no la devuelve y aquí llega None.
        row = self._connection.execute(
            text(f"SELECT {COLUMNS} FROM dbo.invoice WHERE id = :id"), {"id": str(invoice_id)}
        ).one_or_none()
        return _to_invoice(row) if row else None

    def list_recent(self, limit: int) -> list[Invoice]:
        rows = self._connection.execute(
            text(f"SELECT TOP (:limit) {COLUMNS} FROM dbo.invoice ORDER BY created_at DESC, id"), {"limit": limit}
        )
        return [_to_invoice(row) for row in rows]

    def find_by_blob_name(self, blob_name: str) -> Invoice | None:
        row = self._connection.execute(
            text(f"SELECT {COLUMNS} FROM dbo.invoice WHERE blob_name = :blob_name"), {"blob_name": blob_name}
        ).one_or_none()
        return _to_invoice(row) if row else None

    def save(self, invoice: Invoice) -> None:
        # "Concurrencia optimista": solo actualiza si la versión sigue siendo la que leímos.
        # Si alguien más la cambió, no se actualiza ninguna fila y avisamos del conflicto.
        result = self._connection.execute(
            text(
                "UPDATE dbo.invoice SET status = :status, scan_status = :scan_status, version = version + 1 "
                "WHERE id = :id AND version = :version"
            ),
            {
                "status": invoice.status.value,
                "scan_status": invoice.scan_status.value,
                "id": str(invoice.id),
                "version": invoice.version,
            },
        )
        if result.rowcount != 1:
            raise ConcurrentModification


class SqlIdempotencyStore:
    def __init__(self, connection: Connection) -> None:
        self._connection = connection

    def find(self, key: str) -> StoredRequest | None:
        row = self._connection.execute(
            text("SELECT request_hash, invoice_id FROM dbo.idempotency_key WHERE [key] = :key"), {"key": key}
        ).one_or_none()
        return StoredRequest(row.request_hash, UUID(str(row.invoice_id))) if row else None

    def save(self, supplier_id: UUID, key: str, request: StoredRequest) -> None:
        self._connection.execute(
            text(
                "INSERT INTO dbo.idempotency_key (supplier_id, [key], request_hash, invoice_id) "
                "VALUES (:supplier_id, :key, :request_hash, :invoice_id)"
            ),
            {
                "supplier_id": str(supplier_id),
                "key": key,
                "request_hash": request.request_hash,
                "invoice_id": str(request.invoice_id),
            },
        )


class SqlInvoiceUnitOfWork:
    """Junta los repositorios que comparten una misma conexión y transacción."""

    def __init__(self, connection: Connection) -> None:
        self.invoices = SqlInvoiceRepository(connection)
        self.idempotency = SqlIdempotencyStore(connection)


def sql_unit_of_work_factory(engine: Engine):
    """Devuelve la función que el servicio usa para abrir una unidad de trabajo."""

    @contextmanager
    def open_unit_of_work(actor: Actor) -> Iterator[InvoiceUnitOfWork]:
        with unit_of_work(engine, actor) as connection:
            yield SqlInvoiceUnitOfWork(connection)

    return open_unit_of_work

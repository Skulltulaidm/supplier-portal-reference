"""Puertos: lo que el módulo necesita del exterior, descrito sin decir cómo se hace.

Un Protocol es un "contrato": lista los métodos que algo debe tener. El servicio solo conoce
estos contratos, no a SQL Server ni a Azure. Gracias a eso:
  - en producción se conectan las piezas reales (repository.py, integrations/),
  - en pruebas se pueden poner piezas falsas sin tocar el servicio.
"""

from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from portal.modules.invoices.domain import Invoice
from portal.platform.actor import Actor


@dataclass(frozen=True)
class UploadPermission:
    """Permiso temporal para que el navegador suba un archivo directo a Blob Storage."""

    url: str
    expires_at: datetime


@dataclass(frozen=True)
class StoredRequest:
    """Lo que se recuerda de una petición ya atendida, para reconocer reintentos."""

    request_hash: str
    invoice_id: UUID


class BlobStore(Protocol):
    def issue_upload_permission(self, blob_name: str) -> UploadPermission: ...

    def blob_name_from_uri(self, blob_uri: str) -> str: ...


class InvoiceRepository(Protocol):
    """Guardar y consultar facturas."""

    def add(self, invoice: Invoice) -> Invoice: ...

    def get(self, invoice_id: UUID) -> Invoice | None: ...

    def list_recent(self, limit: int) -> list[Invoice]: ...

    def find_by_blob_name(self, blob_name: str) -> Invoice | None: ...

    def save(self, invoice: Invoice) -> None: ...


class IdempotencyStore(Protocol):
    """Recuerda las llaves de idempotencia ya usadas."""

    def find(self, key: str) -> StoredRequest | None: ...

    def save(self, supplier_id: UUID, key: str, request: StoredRequest) -> None: ...


class InvoiceUnitOfWork(Protocol):
    """Todo lo que se usa dentro de una misma transacción."""

    invoices: InvoiceRepository
    idempotency: IdempotencyStore


# Una "fábrica": dado un actor, abre una unidad de trabajo (para usarse con `with`).
UnitOfWorkFactory = Callable[[Actor], AbstractContextManager[InvoiceUnitOfWork]]

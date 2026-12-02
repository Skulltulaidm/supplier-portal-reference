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
    url: str
    expires_at: datetime


@dataclass(frozen=True)
class StoredRequest:
    request_hash: str
    invoice_id: UUID


class BlobStore(Protocol):
    def issue_upload_permission(self, blob_name: str) -> UploadPermission: ...

    def blob_name_from_uri(self, blob_uri: str) -> str: ...


class InvoiceRepository(Protocol):
    def add(self, invoice: Invoice) -> Invoice: ...

    def get(self, invoice_id: UUID) -> Invoice | None: ...

    def list_recent(self, limit: int) -> list[Invoice]: ...

    def find_by_blob_name(self, blob_name: str) -> Invoice | None: ...

    def save(self, invoice: Invoice) -> None: ...


class IdempotencyStore(Protocol):
    def find(self, key: str) -> StoredRequest | None: ...

    def save(self, supplier_id: UUID, key: str, request: StoredRequest) -> None: ...


class InvoiceUnitOfWork(Protocol):
    invoices: InvoiceRepository
    idempotency: IdempotencyStore


UnitOfWorkFactory = Callable[[Actor], AbstractContextManager[InvoiceUnitOfWork]]

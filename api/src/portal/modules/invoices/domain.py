from dataclasses import dataclass, replace
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID


class DomainError(Exception):
    code: str


class InvoiceNotFound(DomainError):
    code = "invoice_not_found"


class DuplicateInvoice(DomainError):
    code = "duplicate_invoice"


class IdempotencyKeyReused(DomainError):
    code = "idempotency_key_reused"


class ConflictingScanResult(DomainError):
    code = "conflicting_scan_result"


class ConcurrentModification(DomainError):
    code = "concurrent_modification"


class InvoiceStatus(StrEnum):
    RECEIVED = "received"
    REJECTED = "rejected"


class ScanStatus(StrEnum):
    PENDING = "pending"
    CLEAN = "clean"
    BLOCKED = "blocked"


@dataclass(frozen=True)
class NewInvoice:
    sat_uuid: UUID
    total: Decimal
    currency: str


@dataclass(frozen=True)
class Invoice:
    id: UUID | None
    supplier_id: UUID
    sat_uuid: UUID
    total: Decimal
    currency: str
    status: InvoiceStatus
    scan_status: ScanStatus
    blob_name: str
    version: int = 1
    created_at: datetime | None = None

    @classmethod
    def receive(cls, supplier_id: UUID, command: NewInvoice) -> "Invoice":
        if command.total <= 0:
            raise ValueError("total must be positive")
        return cls(
            id=None,
            supplier_id=supplier_id,
            sat_uuid=command.sat_uuid,
            total=command.total,
            currency=command.currency,
            status=InvoiceStatus.RECEIVED,
            scan_status=ScanStatus.PENDING,
            blob_name=f"{supplier_id}/{command.sat_uuid}.xml",
        )

    def apply_scan_result(self, clean: bool) -> "Invoice":
        result = ScanStatus.CLEAN if clean else ScanStatus.BLOCKED
        if self.scan_status == result:
            return self
        if self.scan_status != ScanStatus.PENDING:
            raise ConflictingScanResult
        status = self.status if clean else InvoiceStatus.REJECTED
        return replace(self, scan_status=result, status=status)

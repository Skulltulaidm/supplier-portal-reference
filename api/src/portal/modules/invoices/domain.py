"""Dominio de facturas: las reglas del negocio, sin base de datos ni HTTP.

Este archivo no importa FastAPI ni SQLAlchemy a propósito. Así las reglas se pueden probar
rápido y no cambian si mañana cambiamos de base de datos o de framework.
"""

from dataclasses import dataclass, replace
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID


class DomainError(Exception):
    """Base de los errores de negocio. Cada uno lleva un `code` estable que usa la API."""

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


# StrEnum: valores de texto fijos. Evita escribir "received" a mano en muchos lugares.
class InvoiceStatus(StrEnum):
    RECEIVED = "received"
    REJECTED = "rejected"


class ScanStatus(StrEnum):
    PENDING = "pending"  # el archivo aún no se revisa
    CLEAN = "clean"  # sin malware
    BLOCKED = "blocked"  # se detectó malware


@dataclass(frozen=True)
class NewInvoice:
    """Los datos que manda el proveedor para registrar una factura."""

    sat_uuid: UUID
    total: Decimal  # Decimal y nunca float: el dinero no se puede redondear a la mala
    currency: str


# frozen=True: una factura no se modifica; cada cambio crea una copia nueva (ver apply_scan_result).
# Esto evita errores difíciles de rastrear por modificar un objeto compartido.
@dataclass(frozen=True)
class Invoice:
    id: UUID | None  # None mientras no se guarda en la base (la base asigna el id)
    supplier_id: UUID
    sat_uuid: UUID
    total: Decimal
    currency: str
    status: InvoiceStatus
    scan_status: ScanStatus
    blob_name: str  # ruta del archivo XML dentro de Blob Storage
    # Número de versión para "concurrencia optimista": al guardar, la base confirma que nadie
    # cambió la factura entre que la leímos y la guardamos.
    version: int = 1
    created_at: datetime | None = None

    @classmethod
    def receive(cls, supplier_id: UUID, command: NewInvoice) -> "Invoice":
        """Crea una factura nueva. Toda factura empieza 'recibida' y con el archivo 'pendiente'."""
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
            # El nombre del archivo se deriva de datos únicos: no hace falta el id de la base.
            blob_name=f"{supplier_id}/{command.sat_uuid}.xml",
        )

    def apply_scan_result(self, clean: bool) -> "Invoice":
        """Aplica el resultado del escaneo de malware y devuelve la factura actualizada.

        Reglas:
        - Si llega el mismo resultado otra vez, no pasa nada (Service Bus puede entregar un
          mensaje más de una vez; la operación debe ser segura de repetir: "idempotente").
        - Si llega el resultado contrario a uno ya registrado, es un conflicto.
        - Un archivo con malware rechaza la factura.
        """
        result = ScanStatus.CLEAN if clean else ScanStatus.BLOCKED
        if self.scan_status == result:
            return self
        if self.scan_status != ScanStatus.PENDING:
            raise ConflictingScanResult
        status = self.status if clean else InvoiceStatus.REJECTED
        return replace(self, scan_status=result, status=status)  # replace = copia con cambios

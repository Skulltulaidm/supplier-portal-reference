"""Casos de uso de facturas: coordinan el dominio, la base de datos y el almacenamiento.

El servicio decide EL ORDEN de los pasos, pero no sabe de HTTP (eso es del router) ni de SQL
(eso es del repositorio). Solo conoce los contratos de ports.py.
"""

import hashlib
from dataclasses import dataclass
from uuid import UUID

from portal.modules.invoices.domain import (
    IdempotencyKeyReused,
    Invoice,
    InvoiceNotFound,
    NewInvoice,
)
from portal.modules.invoices.ports import BlobStore, StoredRequest, UnitOfWorkFactory, UploadPermission
from portal.platform.actor import Actor

# Máximo de facturas que devuelve el listado.
LIST_LIMIT = 100


@dataclass(frozen=True)
class CreatedInvoice:
    invoice: Invoice
    upload: UploadPermission


def _request_hash(command: NewInvoice) -> str:
    # Una "huella" de los datos de la petición. Sirve para detectar si el proveedor reutiliza
    # la misma llave de idempotencia con datos distintos (eso es un error).
    canonical = f"{command.sat_uuid}|{command.total}|{command.currency}"
    return hashlib.sha256(canonical.encode()).hexdigest()


class InvoiceService:
    # Las dependencias llegan por el constructor ("inyección de dependencias"): el servicio no
    # crea su base de datos ni su almacenamiento, los recibe. Por eso es fácil de probar.
    def __init__(self, unit_of_work: UnitOfWorkFactory, blobs: BlobStore) -> None:
        self._unit_of_work = unit_of_work
        self._blobs = blobs

    def create(self, actor: Actor, command: NewInvoice, idempotency_key: str) -> CreatedInvoice:
        """Registra una factura, o devuelve la ya creada si es un reintento.

        Idempotencia: si la red falla y el navegador repite la petición con la MISMA llave,
        no se crea una segunda factura; se devuelve la primera.
        """
        request_hash = _request_hash(command)
        with self._unit_of_work(actor) as uow:
            stored = uow.idempotency.find(idempotency_key)
            if stored is None:
                # Caso normal: primera vez que vemos esta llave.
                invoice = uow.invoices.add(Invoice.receive(actor.supplier_id, command))
                uow.idempotency.save(actor.supplier_id, idempotency_key, StoredRequest(request_hash, invoice.id))
            elif stored.request_hash != request_hash:
                # Misma llave, otros datos: es un error de quien llama.
                raise IdempotencyKeyReused
            else:
                # Reintento legítimo: devolvemos la factura que ya existe.
                invoice = self._require(uow.invoices.get(stored.invoice_id))
        # El permiso de subida se pide FUERA de la transacción, ya confirmada. Si lo pidiéramos
        # dentro y el commit fallara, el proveedor tendría permiso para una factura inexistente.
        # En un reintento se emite uno nuevo, porque el anterior pudo haber caducado.
        return CreatedInvoice(invoice, self._blobs.issue_upload_permission(invoice.blob_name))

    def get(self, actor: Actor, invoice_id: UUID) -> Invoice:
        with self._unit_of_work(actor) as uow:
            return self._require(uow.invoices.get(invoice_id))

    def list_recent(self, actor: Actor) -> list[Invoice]:
        # No filtramos por proveedor aquí: lo hace la base de datos con seguridad por fila.
        with self._unit_of_work(actor) as uow:
            return uow.invoices.list_recent(LIST_LIMIT)

    def record_scan_result(self, actor: Actor, blob_uri: str, clean: bool) -> None:
        """Guarda el resultado del escaneo de malware que reporta Defender (vía la Function)."""
        blob_name = self._blobs.blob_name_from_uri(blob_uri)
        with self._unit_of_work(actor) as uow:
            invoice = self._require(uow.invoices.find_by_blob_name(blob_name))
            updated = invoice.apply_scan_result(clean)
            # Si el resultado ya estaba registrado, el dominio devuelve el mismo objeto y no
            # hace falta escribir nada.
            if updated is not invoice:
                uow.invoices.save(updated)

    @staticmethod
    def _require(invoice: Invoice | None) -> Invoice:
        if invoice is None:
            raise InvoiceNotFound
        return invoice

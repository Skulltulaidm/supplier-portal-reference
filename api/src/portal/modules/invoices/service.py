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

LIST_LIMIT = 100


@dataclass(frozen=True)
class CreatedInvoice:
    invoice: Invoice
    upload: UploadPermission


def _request_hash(command: NewInvoice) -> str:
    canonical = f"{command.sat_uuid}|{command.total}|{command.currency}"
    return hashlib.sha256(canonical.encode()).hexdigest()


class InvoiceService:
    def __init__(self, unit_of_work: UnitOfWorkFactory, blobs: BlobStore) -> None:
        self._unit_of_work = unit_of_work
        self._blobs = blobs

    def create(self, actor: Actor, command: NewInvoice, idempotency_key: str) -> CreatedInvoice:
        request_hash = _request_hash(command)
        with self._unit_of_work(actor) as uow:
            stored = uow.idempotency.find(idempotency_key)
            if stored is None:
                invoice = uow.invoices.add(Invoice.receive(actor.supplier_id, command))
                uow.idempotency.save(actor.supplier_id, idempotency_key, StoredRequest(request_hash, invoice.id))
            elif stored.request_hash != request_hash:
                raise IdempotencyKeyReused
            else:
                invoice = self._require(uow.invoices.get(stored.invoice_id))
        return CreatedInvoice(invoice, self._blobs.issue_upload_permission(invoice.blob_name))

    def get(self, actor: Actor, invoice_id: UUID) -> Invoice:
        with self._unit_of_work(actor) as uow:
            return self._require(uow.invoices.get(invoice_id))

    def list_recent(self, actor: Actor) -> list[Invoice]:
        with self._unit_of_work(actor) as uow:
            return uow.invoices.list_recent(LIST_LIMIT)

    def record_scan_result(self, actor: Actor, blob_uri: str, clean: bool) -> None:
        blob_name = self._blobs.blob_name_from_uri(blob_uri)
        with self._unit_of_work(actor) as uow:
            invoice = self._require(uow.invoices.find_by_blob_name(blob_name))
            updated = invoice.apply_scan_result(clean)
            if updated is not invoice:
                uow.invoices.save(updated)

    @staticmethod
    def _require(invoice: Invoice | None) -> Invoice:
        if invoice is None:
            raise InvoiceNotFound
        return invoice

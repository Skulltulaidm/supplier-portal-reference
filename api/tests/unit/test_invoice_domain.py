"""Pruebas de las reglas de negocio. No necesitan base de datos: corren en milisegundos."""

from decimal import Decimal
from uuid import uuid4

import pytest

from portal.modules.invoices.domain import (
    ConflictingScanResult,
    Invoice,
    InvoiceStatus,
    NewInvoice,
    ScanStatus,
)


def receive_invoice() -> Invoice:
    return Invoice.receive(uuid4(), NewInvoice(uuid4(), Decimal("1160.00"), "MXN"))


# Una factura recién creada está "recibida" y su archivo aún no se revisa.
def test_new_invoice_waits_for_scan():
    invoice = receive_invoice()
    assert (invoice.status, invoice.scan_status) == (InvoiceStatus.RECEIVED, ScanStatus.PENDING)


# No se puede registrar una factura con total cero o negativo.
def test_non_positive_total_is_rejected():
    with pytest.raises(ValueError):
        Invoice.receive(uuid4(), NewInvoice(uuid4(), Decimal("0"), "MXN"))


# Un archivo limpio no cambia el estado de la factura; solo marca el archivo como limpio.
def test_clean_scan_keeps_invoice_received():
    invoice = receive_invoice().apply_scan_result(clean=True)
    assert (invoice.status, invoice.scan_status) == (InvoiceStatus.RECEIVED, ScanStatus.CLEAN)


# Un archivo con malware rechaza la factura.
def test_blocked_scan_rejects_invoice():
    invoice = receive_invoice().apply_scan_result(clean=False)
    assert (invoice.status, invoice.scan_status) == (InvoiceStatus.REJECTED, ScanStatus.BLOCKED)


# Recibir dos veces el mismo resultado es seguro (Service Bus puede repetir mensajes).
def test_repeated_scan_result_changes_nothing():
    scanned = receive_invoice().apply_scan_result(clean=True)
    assert scanned.apply_scan_result(clean=True) is scanned


# Un resultado contrario a uno ya registrado es un conflicto, no se sobrescribe.
def test_opposite_scan_result_is_a_conflict():
    scanned = receive_invoice().apply_scan_result(clean=True)
    with pytest.raises(ConflictingScanResult):
        scanned.apply_scan_result(clean=False)

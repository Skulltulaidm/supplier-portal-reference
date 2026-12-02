from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from portal.modules.invoices.domain import ConcurrentModification, Invoice, NewInvoice
from portal.modules.invoices.repository import sql_unit_of_work_factory
from portal.platform.actor import Actor


def new_invoice(supplier_id):
    return Invoice.receive(supplier_id, NewInvoice(uuid4(), Decimal("100.00"), "MXN"))


def test_second_supplier_on_the_reused_connection_sees_nothing(single_connection_engine, supplier_ids):
    supplier_a, supplier_b = supplier_ids
    open_uow = sql_unit_of_work_factory(single_connection_engine)

    with open_uow(Actor.supplier(supplier_a)) as uow:
        invoice = uow.invoices.add(new_invoice(supplier_a))

    with open_uow(Actor.supplier(supplier_b)) as uow:
        assert uow.invoices.get(invoice.id) is None
        assert uow.invoices.list_recent(100) == []

    with open_uow(Actor.supplier(supplier_a)) as uow:
        assert uow.invoices.get(invoice.id) is not None


def test_supplier_cannot_update_another_suppliers_invoice(single_connection_engine, supplier_ids):
    supplier_a, supplier_b = supplier_ids
    open_uow = sql_unit_of_work_factory(single_connection_engine)
    with open_uow(Actor.supplier(supplier_a)) as uow:
        invoice = uow.invoices.add(new_invoice(supplier_a))

    with open_uow(Actor.supplier(supplier_b)) as uow:
        with pytest.raises(ConcurrentModification):
            uow.invoices.save(invoice.apply_scan_result(clean=False))


def test_supplier_cannot_insert_for_another_supplier(single_connection_engine, supplier_ids):
    supplier_a, supplier_b = supplier_ids
    open_uow = sql_unit_of_work_factory(single_connection_engine)

    with pytest.raises(DBAPIError):
        with open_uow(Actor.supplier(supplier_b)) as uow:
            uow.invoices.add(new_invoice(supplier_a))


def test_context_is_cleared_after_the_unit_of_work(single_connection_engine, supplier_ids):
    supplier_a, _ = supplier_ids
    open_uow = sql_unit_of_work_factory(single_connection_engine)
    with open_uow(Actor.supplier(supplier_a)) as uow:
        uow.invoices.add(new_invoice(supplier_a))

    with single_connection_engine.connect() as connection:
        remaining = connection.execute(text("SELECT COUNT(*) FROM dbo.invoice")).scalar_one()
    assert remaining == 0


def test_system_actor_sees_every_supplier(single_connection_engine, supplier_ids):
    supplier_a, supplier_b = supplier_ids
    open_uow = sql_unit_of_work_factory(single_connection_engine)
    for supplier in (supplier_a, supplier_b):
        with open_uow(Actor.supplier(supplier)) as uow:
            uow.invoices.add(new_invoice(supplier))

    with open_uow(Actor.system()) as uow:
        suppliers_seen = {invoice.supplier_id for invoice in uow.invoices.list_recent(100)}
    assert {supplier_a, supplier_b} <= suppliers_seen

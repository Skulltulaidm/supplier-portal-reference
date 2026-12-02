"""Pruebas de la API completa: HTTP, SQL Server y Azurite (emulador de Blob Storage)."""

from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient

from portal.main import create_app


@pytest.fixture
def client(settings, blob_store, supplier_ids):
    with TestClient(create_app(settings)) as test_client:
        yield test_client


def supplier_headers(supplier_id, key=None):
    return {"authorization": f"Bearer dev:supplier:{supplier_id}", "idempotency-key": key or uuid4().hex}


INTERNAL = {"authorization": "Bearer dev:app:Portal.Internal"}


def create_invoice(client, supplier_id, **overrides):
    body = {"sat_uuid": str(uuid4()), "total": "1160.00", "currency": "MXN", **overrides}
    return client.post("/v1/invoices", json=body, headers=supplier_headers(supplier_id))


def blob_uri(upload_url: str) -> str:
    return upload_url.split("?")[0]


# El permiso de subida deja crear el archivo, pero la misma URL no sirve para leerlo.
def test_upload_permission_allows_create_but_not_read(client, supplier_ids):
    created = create_invoice(client, supplier_ids[0]).json()
    upload = created["upload"]

    put = httpx.put(upload["url"], content=b"<cfdi/>", headers=upload["headers"])
    read = httpx.get(upload["url"])

    assert put.status_code == 201
    assert read.status_code == 403


# Repetir la petición con la misma llave devuelve la misma factura; con otros datos, error.
def test_same_idempotency_key_returns_the_same_invoice(client, supplier_ids):
    headers = supplier_headers(supplier_ids[0], key="retry-1")
    body = {"sat_uuid": str(uuid4()), "total": "50.00", "currency": "MXN"}

    first = client.post("/v1/invoices", json=body, headers=headers)
    second = client.post("/v1/invoices", json=body, headers=headers)
    other_body = client.post("/v1/invoices", json={**body, "total": "51.00"}, headers=headers)

    assert first.json()["id"] == second.json()["id"]
    assert other_body.status_code == 422
    assert other_body.json()["code"] == "idempotency_key_reused"


# Sin la cabecera Idempotency-Key se rechaza con un error en formato RFC 9457.
def test_missing_idempotency_key_is_a_problem_document(client, supplier_ids):
    headers = {"authorization": f"Bearer dev:supplier:{supplier_ids[0]}"}
    response = client.post("/v1/invoices", json={"sat_uuid": str(uuid4()), "total": "1.00", "currency": "MXN"}, headers=headers)

    assert response.status_code == 422
    assert response.headers["content-type"] == "application/problem+json"


# Registrar dos veces el mismo UUID del SAT da 409.
def test_duplicate_sat_uuid_is_a_conflict(client, supplier_ids):
    sat_uuid = str(uuid4())
    create_invoice(client, supplier_ids[0], sat_uuid=sat_uuid)

    response = create_invoice(client, supplier_ids[0], sat_uuid=sat_uuid)

    assert (response.status_code, response.json()["code"]) == (409, "duplicate_invoice")


# Un proveedor que pide la factura de otro recibe 404, como si no existiera.
def test_another_supplier_gets_not_found(client, supplier_ids):
    invoice_id = create_invoice(client, supplier_ids[0]).json()["id"]

    response = client.get(f"/v1/invoices/{invoice_id}", headers=supplier_headers(supplier_ids[1]))

    assert (response.status_code, response.json()["code"]) == (404, "invoice_not_found")


# La ruta interna exige token (401 sin él) y el rol Portal.Internal (403 si es un proveedor).
def test_internal_route_requires_the_internal_role(client, supplier_ids):
    body = {"blob_uri": "http://x/invoices/a/b.xml", "clean": True}

    assert client.post("/v1/internal/scan-results", json=body).status_code == 401
    assert client.post("/v1/internal/scan-results", json=body, headers=supplier_headers(supplier_ids[0])).status_code == 403


# Un resultado limpio se registra; repetirlo no causa error ni cambios.
def test_clean_scan_is_recorded_and_repeating_it_is_harmless(client, supplier_ids):
    created = create_invoice(client, supplier_ids[0]).json()
    body = {"blob_uri": blob_uri(created["upload"]["url"]), "clean": True}

    first = client.post("/v1/internal/scan-results", json=body, headers=INTERNAL)
    again = client.post("/v1/internal/scan-results", json=body, headers=INTERNAL)
    invoice = client.get(f"/v1/invoices/{created['id']}", headers=supplier_headers(supplier_ids[0])).json()

    assert (first.status_code, again.status_code) == (204, 204)
    assert (invoice["status"], invoice["scan_status"]) == ("received", "clean")


# Un resultado con malware deja la factura rechazada.
def test_blocked_scan_rejects_the_invoice(client, supplier_ids):
    created = create_invoice(client, supplier_ids[0]).json()
    body = {"blob_uri": blob_uri(created["upload"]["url"]), "clean": False}

    client.post("/v1/internal/scan-results", json=body, headers=INTERNAL)
    invoice = client.get(f"/v1/invoices/{created['id']}", headers=supplier_headers(supplier_ids[0])).json()

    assert (invoice["status"], invoice["scan_status"]) == ("rejected", "blocked")


# Un resultado para un archivo que no pertenece a ninguna factura da 404.
def test_scan_result_for_an_unknown_blob_is_not_found(client):
    body = {"blob_uri": "http://127.0.0.1:10000/devstoreaccount1/invoices/nobody/none.xml", "clean": True}

    response = client.post("/v1/internal/scan-results", json=body, headers=INTERNAL)

    assert response.status_code == 404


# Con Front Door configurado, una petición sin su cabecera se bloquea; /healthz queda exenta.
def test_front_door_check_blocks_direct_access(settings, blob_store, supplier_ids):
    app = create_app(settings.model_copy(update={"front_door_id": "fd-123"}))
    headers = {"authorization": f"Bearer dev:supplier:{supplier_ids[0]}"}
    with TestClient(app) as client:
        assert client.get("/healthz").status_code == 200
        assert client.get("/v1/invoices", headers=headers).status_code == 403
        assert client.get("/v1/invoices", headers={**headers, "x-azure-fdid": "fd-123"}).status_code == 200

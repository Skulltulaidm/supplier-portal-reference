"""Endpoints HTTP de facturas.

El router solo traduce entre HTTP y el servicio: recibe la petición, llama al servicio y arma la
respuesta. No contiene reglas de negocio ni SQL.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request, Response

from portal.modules.invoices.domain import (
    ConcurrentModification,
    ConflictingScanResult,
    DuplicateInvoice,
    IdempotencyKeyReused,
    InvoiceNotFound,
    NewInvoice,
)
from portal.modules.invoices.schemas import (
    InvoiceCreatedOut,
    InvoiceIn,
    InvoiceOut,
    ScanResultIn,
    UploadOut,
)
from portal.modules.invoices.service import InvoiceService
from portal.platform.actor import Actor
from portal.platform.auth import internal_actor, supplier_actor
from portal.platform.errors import Problem

# Cada error de negocio se convierte en: (código HTTP, título, detalle en español).
PROBLEMS: dict[type[Exception], Problem] = {
    InvoiceNotFound: (404, "Factura no encontrada", "No existe una factura con ese identificador."),
    DuplicateInvoice: (409, "Factura duplicada", "Ya se registró una factura con ese UUID del SAT."),
    IdempotencyKeyReused: (
        422, "Llave de idempotencia repetida", "Esa llave ya se usó con datos distintos."
    ),
    ConflictingScanResult: (409, "Resultado de escaneo en conflicto", "El archivo ya tenía otro resultado."),
    ConcurrentModification: (409, "Cambio simultáneo", "La factura cambió. Vuelve a cargarla."),
}


def get_service(request: Request) -> InvoiceService:
    # El servicio se arma una sola vez al arrancar (main.py) y se guarda en app.state.
    return request.app.state.invoice_service


# Annotated + Depends: "FastAPI, antes de ejecutar el endpoint, obtén el servicio con get_service".
Service = Annotated[InvoiceService, Depends(get_service)]

# Rutas públicas (las usa el proveedor desde el navegador) y rutas internas (las usan las Functions).
# Front Door bloquea /v1/internal desde Internet; además la API exige un rol especial.
router = APIRouter(prefix="/v1/invoices", tags=["invoices"])
internal_router = APIRouter(prefix="/v1/internal", tags=["internal"])


@router.post("", status_code=201, response_model=InvoiceCreatedOut)
def create_invoice(
    body: InvoiceIn,
    # Header(...) exige la cabecera Idempotency-Key; sin ella la petición se rechaza con 422.
    idempotency_key: Annotated[str, Header(min_length=1, max_length=100)],
    actor: Annotated[Actor, Depends(supplier_actor)],
    service: Service,
) -> InvoiceCreatedOut:
    created = service.create(actor, NewInvoice(body.sat_uuid, body.total, body.currency), idempotency_key)
    upload = UploadOut(url=created.upload.url, expires_at=created.upload.expires_at)
    return InvoiceCreatedOut(**InvoiceOut.model_validate(created.invoice, from_attributes=True).model_dump(), upload=upload)


@router.get("", response_model=list[InvoiceOut])
def list_invoices(actor: Annotated[Actor, Depends(supplier_actor)], service: Service):
    return service.list_recent(actor)


@router.get("/{invoice_id}", response_model=InvoiceOut)
def get_invoice(invoice_id: UUID, actor: Annotated[Actor, Depends(supplier_actor)], service: Service):
    # Si la factura es de otro proveedor responde 404 (no 403): así no se revela que existe.
    return service.get(actor, invoice_id)


@internal_router.post("/scan-results", status_code=204)
def record_scan_result(body: ScanResultIn, actor: Annotated[Actor, Depends(internal_actor)], service: Service) -> Response:
    # 204 = "listo, sin contenido que devolver". Lo llama la Azure Function, no una persona.
    service.record_scan_result(actor, body.blob_uri, body.clean)
    return Response(status_code=204)

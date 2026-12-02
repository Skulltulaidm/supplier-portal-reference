"""Formas de los datos que entran y salen por HTTP.

Pydantic valida automáticamente: si el JSON no cumple, FastAPI responde 422 antes de que el
código del endpoint se ejecute. Estos modelos son el "contrato" que ve el frontend.
"""

from datetime import datetime
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, Field

# Cabeceras que el navegador debe enviar al subir el archivo a Blob Storage.
UPLOAD_HEADERS = {"x-ms-blob-type": "BlockBlob"}


class InvoiceIn(BaseModel):
    """Lo que manda el proveedor para registrar una factura."""

    sat_uuid: UUID
    # gt=0: mayor que cero. max_digits/decimal_places: hasta 18 dígitos con 2 decimales.
    total: Annotated[Decimal, Field(gt=0, max_digits=18, decimal_places=2)]
    # Tres letras mayúsculas, por ejemplo MXN o USD.
    currency: Annotated[str, Field(pattern=r"^[A-Z]{3}$")]


class InvoiceOut(BaseModel):
    id: UUID
    sat_uuid: UUID
    total: Decimal
    currency: str
    status: str
    scan_status: str
    created_at: datetime


class UploadOut(BaseModel):
    """Instrucciones para que el navegador suba el archivo directo a Blob Storage."""

    url: str
    method: str = "PUT"
    headers: dict[str, str] = UPLOAD_HEADERS
    expires_at: datetime


class InvoiceCreatedOut(InvoiceOut):
    upload: UploadOut


class ScanResultIn(BaseModel):
    """Lo que manda la Azure Function al reportar el resultado del escaneo."""

    blob_uri: str
    clean: bool

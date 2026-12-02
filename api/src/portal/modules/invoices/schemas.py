from datetime import datetime
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, Field

UPLOAD_HEADERS = {"x-ms-blob-type": "BlockBlob"}


class InvoiceIn(BaseModel):
    sat_uuid: UUID
    total: Annotated[Decimal, Field(gt=0, max_digits=18, decimal_places=2)]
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
    url: str
    method: str = "PUT"
    headers: dict[str, str] = UPLOAD_HEADERS
    expires_at: datetime


class InvoiceCreatedOut(InvoiceOut):
    upload: UploadOut


class ScanResultIn(BaseModel):
    blob_uri: str
    clean: bool

"""Punto de arranque de la API: aquí se conectan todas las piezas.

Este es el único archivo que conoce las piezas concretas (SQL Server, Azure Blob). Los demás solo
conocen contratos. Si mañana cambia la base o el almacenamiento, el cambio se hace aquí.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI

from portal.integrations.blob_storage import AzureBlobStore
from portal.modules.invoices.repository import sql_unit_of_work_factory
from portal.modules.invoices.router import PROBLEMS, internal_router, router
from portal.modules.invoices.service import InvoiceService
from portal.platform.auth import DevTokenVerifier
from portal.platform.config import Settings
from portal.platform.db import build_engine
from portal.platform.errors import install_error_handlers
from portal.platform.front_door import HEALTH_PATH, install_front_door_check

# Dirección del frontend en desarrollo (Vite); se autoriza para subir archivos a Blob local.
LOCAL_WEB_ORIGINS = ["http://localhost:5173"]


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    # Seguro por defecto: solo existe el verificador de desarrollo, así que fuera de "local"
    # la aplicación se niega a arrancar en lugar de aceptar tokens falsos.
    if settings.environment != "local":
        raise RuntimeError("Only the local dev token verifier exists; wire the Entra verifier before deploying.")
    blobs = AzureBlobStore(
        settings.blob_account_url,
        settings.blob_account_name,
        settings.blob_container,
        settings.blob_account_key,
        settings.upload_permission_minutes,
    )

    # Código que se ejecuta una vez al arrancar la aplicación.
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if settings.environment == "local":
            blobs.prepare_local_container(LOCAL_WEB_ORIGINS)
        yield

    app = FastAPI(title="Portal de Proveedores DIRAM", lifespan=lifespan)
    # Armamos el servicio con sus dependencias reales: base de datos SQL y almacenamiento Blob.
    app.state.invoice_service = InvoiceService(sql_unit_of_work_factory(build_engine(settings.database_url)), blobs)
    app.state.token_verifier = DevTokenVerifier()

    app.include_router(router)
    app.include_router(internal_router)
    install_error_handlers(app, PROBLEMS)
    if settings.front_door_id:
        install_front_door_check(app, settings.front_door_id)

    @app.get(HEALTH_PATH)
    def healthz() -> dict[str, str]:
        # Azure consulta esta ruta para saber si la aplicación está viva.
        return {"status": "ok"}

    return app

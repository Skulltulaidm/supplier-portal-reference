"""Preparación común de las pruebas: configuración, conexión a SQL Server y a Azurite.

Las pruebas de integración se saltan solas si los contenedores no están encendidos
(docker compose up -d).
"""

import os
import uuid

import pymssql
import pytest
from azure.core.exceptions import ServiceRequestError
from sqlalchemy import create_engine

from portal.integrations.blob_storage import AzureBlobStore
from portal.main import LOCAL_WEB_ORIGINS
from portal.platform.config import Settings

# Llave PÚBLICA del emulador Azurite (documentada por Microsoft). No es un secreto.
AZURITE_KEY = "Eby8vdM02xNOcqFlqUwJPLlmEtlCDXJ1OUzFT50uSRZ6IFsuFq2UVErCz4I6tq/K1SZFPTOtr/KBHBeksoGMGw=="
APP_PASSWORD = os.environ.get("APP_PASSWORD", "App-Dev-Passw0rd!")
SA_PASSWORD = os.environ.get("SA_PASSWORD", "Dev-Only-Passw0rd!")
DB_PORT = int(os.environ.get("DB_PORT", "14333"))


@pytest.fixture(scope="session")
def settings() -> Settings:
    return Settings(
        environment="local",
        database_url=f"mssql+pymssql://portal_app:{APP_PASSWORD}@localhost:{DB_PORT}/portal",
        blob_account_name="devstoreaccount1",
        blob_account_url="http://127.0.0.1:10000/devstoreaccount1",
        blob_account_key=AZURITE_KEY,
    )


@pytest.fixture(scope="session")
def admin_connection():
    try:
        connection = pymssql.connect("localhost", "sa", SA_PASSWORD, "portal", port=DB_PORT, autocommit=True, login_timeout=3)
    except pymssql.Error:
        pytest.skip("SQL Server is not running: docker compose up -d && run scripts/migrate.py")
    yield connection
    connection.close()


@pytest.fixture
# Crea dos proveedores nuevos por prueba, para que las pruebas no dependan unas de otras.
def supplier_ids(admin_connection) -> tuple[uuid.UUID, uuid.UUID]:
    ids = []
    cursor = admin_connection.cursor()
    for name in ("Proveedor A", "Proveedor B"):
        supplier_id = uuid.uuid4()
        cursor.execute(
            "INSERT INTO dbo.supplier (id, legal_name, tax_id) VALUES (%s, %s, %s)",
            (str(supplier_id), name, f"TAX{supplier_id.hex[:12]}"),
        )
        ids.append(supplier_id)
    return ids[0], ids[1]


@pytest.fixture(scope="session")
# Un engine con UNA sola conexión: así se prueba que la identidad no se filtra al reutilizarla.
def single_connection_engine(settings: Settings, admin_connection):
    return create_engine(settings.database_url, pool_size=1, max_overflow=0)


@pytest.fixture(scope="session")
def blob_store(settings: Settings) -> AzureBlobStore:
    store = AzureBlobStore(
        settings.blob_account_url, settings.blob_account_name, settings.blob_container,
        settings.blob_account_key, settings.upload_permission_minutes,
    )
    try:
        store.prepare_local_container(LOCAL_WEB_ORIGINS)
    except ServiceRequestError:
        pytest.skip("Azurite is not running: docker compose up -d")
    return store

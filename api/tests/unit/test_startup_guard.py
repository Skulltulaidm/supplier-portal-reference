"""Pruebas de que la aplicación arranca de forma segura."""

import pytest
from pydantic import ValidationError

from portal.main import create_app
from portal.platform.config import Settings

SETTINGS = {
    "database_url": "mssql+pymssql://user:secret@localhost/portal",
    "blob_account_name": "account",
    "blob_account_url": "http://localhost:10000/account",
}


# Sin PORTAL_ENVIRONMENT la configuración falla: no hay un valor por defecto que abra la puerta.
def test_environment_must_be_set_explicitly(monkeypatch):
    monkeypatch.delenv("PORTAL_ENVIRONMENT", raising=False)
    with pytest.raises(ValidationError):
        Settings(**SETTINGS)


# Fuera de "local" la app no arranca, porque solo existen tokens de desarrollo.
def test_app_refuses_to_start_with_dev_tokens_outside_local():
    with pytest.raises(RuntimeError):
        create_app(Settings(environment="production", **SETTINGS))

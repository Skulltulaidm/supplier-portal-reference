"""Configuración de la aplicación, leída de variables de entorno.

Cada campo se llena con la variable PORTAL_<NOMBRE EN MAYÚSCULAS>.
Por ejemplo, `database_url` se lee de PORTAL_DATABASE_URL.
Así los secretos y las direcciones no viven dentro del código.
"""

from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="PORTAL_")

    # Sin valor por defecto a propósito: si se olvida la variable, la app no arranca.
    # Con un valor por defecto "local", un despliegue olvidadizo aceptaría tokens de desarrollo.
    environment: Literal["local", "production"]

    database_url: str

    blob_account_name: str
    blob_account_url: str
    blob_container: str = "invoices"
    # Solo se usa en local (la llave pública del emulador). En Azure se firma con identidad
    # administrada y esta variable queda vacía.
    blob_account_key: str | None = None
    # Cuánto tiempo vale el permiso de subida que se entrega al navegador.
    upload_permission_minutes: int = 10

    # Identificador de nuestro Front Door. Si se define, la API rechaza lo que no venga de él.
    front_door_id: str | None = None

from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="PORTAL_")

    environment: Literal["local", "production"]
    database_url: str
    blob_account_name: str
    blob_account_url: str
    blob_container: str = "invoices"
    blob_account_key: str | None = None
    upload_permission_minutes: int = 10
    front_door_id: str | None = None

from datetime import UTC, datetime, timedelta
from urllib.parse import quote, unquote, urlparse

from azure.core.exceptions import ResourceExistsError
from azure.identity import DefaultAzureCredential
from azure.storage.blob import BlobSasPermissions, BlobServiceClient, CorsRule, generate_blob_sas

from portal.modules.invoices.ports import UploadPermission


class AzureBlobStore:
    """Issues create-only SAS tokens. Without an account key it signs with a user delegation key."""

    def __init__(
        self, account_url: str, account_name: str, container: str, account_key: str | None, permission_minutes: int
    ) -> None:
        self._account_url = account_url.rstrip("/")
        self._account_name = account_name
        self._container = container
        self._account_key = account_key
        self._permission_minutes = permission_minutes
        self._client = BlobServiceClient(
            self._account_url, credential=account_key or DefaultAzureCredential()
        )

    def issue_upload_permission(self, blob_name: str) -> UploadPermission:
        now = datetime.now(UTC)
        expires_at = now + timedelta(minutes=self._permission_minutes)
        token = generate_blob_sas(
            account_name=self._account_name,
            container_name=self._container,
            blob_name=blob_name,
            account_key=self._account_key,
            # shortcut: one delegation key request per permission, cache it if upload volume grows
            user_delegation_key=None if self._account_key else self._client.get_user_delegation_key(now, expires_at),
            permission=BlobSasPermissions(create=True),
            start=now - timedelta(minutes=1),
            expiry=expires_at,
        )
        url = f"{self._account_url}/{self._container}/{quote(blob_name)}?{token}"
        return UploadPermission(url, expires_at)

    def blob_name_from_uri(self, blob_uri: str) -> str:
        path = unquote(urlparse(blob_uri).path)
        marker = f"/{self._container}/"
        return path.split(marker, 1)[1]

    def prepare_local_container(self, allowed_origins: list[str]) -> None:
        try:
            self._client.create_container(self._container)
        except ResourceExistsError:
            pass
        self._client.set_service_properties(
            cors=[
                CorsRule(
                    allowed_origins,
                    ["PUT"],
                    allowed_headers=["x-ms-blob-type", "content-type"],
                    exposed_headers=[],
                    max_age_in_seconds=600,
                )
            ]
        )

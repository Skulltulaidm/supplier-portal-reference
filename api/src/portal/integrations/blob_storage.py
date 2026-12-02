"""Adaptador de Azure Blob Storage: emite permisos temporales de subida.

Los archivos NUNCA pasan por la API. La API entrega al navegador una URL con una firma (SAS)
que solo permite crear UN archivo, durante pocos minutos. El navegador sube directo a Blob.
"""

from datetime import UTC, datetime, timedelta
from urllib.parse import quote, unquote, urlparse

from azure.core.exceptions import ResourceExistsError
from azure.identity import DefaultAzureCredential
from azure.storage.blob import BlobSasPermissions, BlobServiceClient, CorsRule, generate_blob_sas

from portal.modules.invoices.ports import UploadPermission


class AzureBlobStore:
    """Emite SAS de solo creación. Sin llave de cuenta, firma con una "user delegation key"."""

    def __init__(
        self, account_url: str, account_name: str, container: str, account_key: str | None, permission_minutes: int
    ) -> None:
        self._account_url = account_url.rstrip("/")
        self._account_name = account_name
        self._container = container
        self._account_key = account_key
        self._permission_minutes = permission_minutes
        # Con llave de cuenta (solo el emulador local) se autentica con ella. En Azure se usa
        # DefaultAzureCredential: la identidad administrada de la aplicación, sin contraseñas.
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
            # Atajo: se pide una llave de delegación por cada permiso. Si crece el volumen de cargas,
            # conviene guardarla en caché.
            user_delegation_key=None if self._account_key else self._client.get_user_delegation_key(now, expires_at),
            # create=True: el permiso SOLO deja crear el archivo; no leerlo, no borrarlo, no listarlo.
            permission=BlobSasPermissions(create=True),
            # Empieza un minuto antes por si el reloj de quien sube va un poco atrasado.
            start=now - timedelta(minutes=1),
            expiry=expires_at,
        )
        url = f"{self._account_url}/{self._container}/{quote(blob_name)}?{token}"
        return UploadPermission(url, expires_at)

    def blob_name_from_uri(self, blob_uri: str) -> str:
        """Extrae el nombre del archivo de la URL completa que reporta Defender."""
        path = unquote(urlparse(blob_uri).path)
        marker = f"/{self._container}/"
        return path.split(marker, 1)[1]

    def prepare_local_container(self, allowed_origins: list[str]) -> None:
        """Solo para desarrollo local: crea el contenedor y permite subir desde el navegador.

        CORS: por seguridad, el navegador no deja que una página (localhost:5173) escriba en otro
        servidor (Blob) salvo que ese servidor lo autorice. Aquí se autoriza el PUT desde el frontend.
        En Azure real esto se configura en la cuenta de almacenamiento.
        """
        try:
            self._client.create_container(self._container)
        except ResourceExistsError:
            pass  # ya existe: no hay nada que hacer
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

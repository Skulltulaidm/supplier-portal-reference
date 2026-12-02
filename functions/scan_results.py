"""Lógica de la Function que atiende los resultados del escaneo de malware.

Una Function no contiene reglas de negocio: lee el mensaje, llama a la API y revisa la respuesta.
Está separada de function_app.py para poder probarla sin Azure.
"""

import json
import logging
from dataclasses import dataclass
from http import HTTPStatus

import httpx

logger = logging.getLogger(__name__)

# Textos que usa Defender for Storage en el campo scanResultType.
CLEAN_RESULT = "No threats found"
MALICIOUS_RESULT = "Malicious"


@dataclass(frozen=True)
class ScanEvent:
    blob_uri: str
    clean: bool


def parse_event(body: bytes) -> ScanEvent:
    """Lee el evento de Defender y extrae la URL del archivo y si está limpio."""
    data = json.loads(body)["data"]
    result = data["scanResultType"]
    # Un valor desconocido NO se interpreta como "limpio" ni como "malicioso": adivinar podría
    # aprobar un archivo peligroso o rechazar uno sano. Se lanza error y el mensaje se aparta.
    if result not in (CLEAN_RESULT, MALICIOUS_RESULT):
        raise ValueError(f"Unrecognized scan result: {result}")
    return ScanEvent(data["blobUri"], result == CLEAN_RESULT)


def handle_message(body: bytes, api: httpx.Client) -> None:
    """Procesa un mensaje: avisa a la API. Si lanza excepción, Service Bus lo reintenta."""
    event = parse_event(body)
    response = api.post("/v1/internal/scan-results", json={"blob_uri": event.blob_uri, "clean": event.clean})
    # 404: el archivo no pertenece a ninguna factura (por ejemplo, otro archivo del contenedor).
    # Reintentar no serviría de nada, así que el mensaje se da por atendido.
    if response.status_code == HTTPStatus.NOT_FOUND:
        logger.warning("No invoice owns blob %s; completing the message", event.blob_uri)
        return
    # Cualquier otro error (429, 503, 409...) lanza excepción: Service Bus vuelve a entregar el
    # mensaje y, tras 10 intentos, lo manda a la cola de mensajes fallidos para revisarlo.
    response.raise_for_status()

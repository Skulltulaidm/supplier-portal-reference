import json
import logging
from dataclasses import dataclass
from http import HTTPStatus

import httpx

logger = logging.getLogger(__name__)

CLEAN_RESULT = "No threats found"
MALICIOUS_RESULT = "Malicious"


@dataclass(frozen=True)
class ScanEvent:
    blob_uri: str
    clean: bool


def parse_event(body: bytes) -> ScanEvent:
    data = json.loads(body)["data"]
    result = data["scanResultType"]
    if result not in (CLEAN_RESULT, MALICIOUS_RESULT):
        raise ValueError(f"Unrecognized scan result: {result}")
    return ScanEvent(data["blobUri"], result == CLEAN_RESULT)


def handle_message(body: bytes, api: httpx.Client) -> None:
    event = parse_event(body)
    response = api.post("/v1/internal/scan-results", json={"blob_uri": event.blob_uri, "clean": event.clean})
    if response.status_code == HTTPStatus.NOT_FOUND:
        logger.warning("No invoice owns blob %s; completing the message", event.blob_uri)
        return
    response.raise_for_status()

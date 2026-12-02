import json

import httpx
import pytest

from scan_results import handle_message, parse_event

BLOB_URI = "https://stdiramup.blob.core.windows.net/invoices/supplier/invoice.xml"


def event_body(scan_result: str) -> bytes:
    event = {
        "eventType": "Microsoft.Security.MalwareScanningResult",
        "data": {"blobUri": BLOB_URI, "scanResultType": scan_result},
    }
    return json.dumps(event).encode()


def api_returning(status_code: int, requests: list) -> httpx.Client:
    def respond(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(status_code)

    return httpx.Client(base_url="http://api", transport=httpx.MockTransport(respond))


def test_clean_result_is_reported_as_clean():
    assert parse_event(event_body("No threats found")).clean is True


def test_malicious_result_is_reported_as_not_clean():
    assert parse_event(event_body("Malicious")).clean is False


def test_unrecognized_result_is_never_guessed():
    with pytest.raises(ValueError):
        parse_event(event_body("Unknown"))


def test_message_is_forwarded_to_the_internal_route():
    requests = []
    handle_message(event_body("Malicious"), api_returning(204, requests))

    assert requests[0].url.path == "/v1/internal/scan-results"
    assert json.loads(requests[0].content) == {"blob_uri": BLOB_URI, "clean": False}


def test_blob_without_invoice_completes_the_message():
    handle_message(event_body("No threats found"), api_returning(404, []))


@pytest.mark.parametrize("status_code", [429, 503, 409])
def test_other_failures_raise_so_service_bus_redelivers(status_code):
    with pytest.raises(httpx.HTTPStatusError):
        handle_message(event_body("No threats found"), api_returning(status_code, []))

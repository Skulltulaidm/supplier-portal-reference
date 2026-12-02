import os

import azure.functions as func
import httpx
from azure.identity import DefaultAzureCredential

from scan_results import handle_message

app = func.FunctionApp()
credential = DefaultAzureCredential()


def _authenticated_client() -> httpx.Client:
    token = credential.get_token(os.environ["PORTAL_API_SCOPE"]).token
    return httpx.Client(
        base_url=os.environ["PORTAL_API_URL"], timeout=10, headers={"authorization": f"Bearer {token}"}
    )


@app.service_bus_queue_trigger(arg_name="message", queue_name="scan-results", connection="SERVICE_BUS")
def on_scan_result(message: func.ServiceBusMessage) -> None:
    with _authenticated_client() as api:
        handle_message(message.get_body(), api)

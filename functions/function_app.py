"""Registro de las Azure Functions: cada una se ejecuta cuando llega un mensaje a su cola (scan-results y send-email)."""

import os

import azure.functions as func
import httpx
from azure.communication.email import EmailClient
from azure.identity import DefaultAzureCredential

from scan_results import handle_message
from send_email import AcsEmailSender
from send_email import handle_message as handle_email_message

app = func.FunctionApp()
# Credencial de la identidad administrada de la Function: no hay contraseñas en el código.
credential = DefaultAzureCredential()


def _authenticated_client() -> httpx.Client:
    # La dirección de la API y el "scope" del token vienen de la configuración de la Function
    # (variables de entorno), no del código.
    token = credential.get_token(os.environ["PORTAL_API_SCOPE"]).token
    return httpx.Client(
        # timeout: nunca se espera indefinidamente a la API.
        base_url=os.environ["PORTAL_API_URL"], timeout=10, headers={"authorization": f"Bearer {token}"}
    )


# El decorador conecta esta función con la cola: Azure la ejecuta por cada mensaje.
# connection="SERVICE_BUS" es el nombre de la configuración que indica a qué Service Bus conectarse.
@app.service_bus_queue_trigger(arg_name="message", queue_name="scan-results", connection="SERVICE_BUS")
def on_scan_result(message: func.ServiceBusMessage) -> None:
    with _authenticated_client() as api:
        handle_message(message.get_body(), api)


# Segunda Function: envía los correos del portal. Lee la cola "send-email".
# ACS_ENDPOINT y EMAIL_SENDER son configuración de la Function (ver README), no están en el código.
@app.service_bus_queue_trigger(arg_name="message", queue_name="send-email", connection="SERVICE_BUS")
def on_send_email(message: func.ServiceBusMessage) -> None:
    client = EmailClient(os.environ["ACS_ENDPOINT"], credential)
    handle_email_message(message.get_body(), AcsEmailSender(client, os.environ["EMAIL_SENDER"]))

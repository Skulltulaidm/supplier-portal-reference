"""Envío de correos del portal con Azure Communication Services (ACS).

Flujo: la API (o cualquier proceso) deja un mensaje en la cola `send-email`; una Function lo lee,
arma el correo con una plantilla y lo entrega a ACS. Así, si ACS falla, el mensaje se reintenta
y la petición del proveedor nunca se queda esperando un correo.

Formato del mensaje (JSON):
    {"template": "invoice_rejected", "to": "proveedor@example.com", "data": {"sat_uuid": "..."}}
"""

import html
import json
from dataclasses import dataclass
from typing import Protocol

from azure.communication.email import EmailClient


@dataclass(frozen=True)
class Email:
    to: str
    subject: str
    plain_text: str
    html: str


@dataclass(frozen=True)
class Template:
    subject: str
    body: str  # usa {campos} que vienen en "data"


# Plantillas por nombre. El texto es lo que lee el proveedor, por eso va en español.
TEMPLATES = {
    "invoice_received": Template(
        "Recibimos tu factura",
        "Recibimos la factura {sat_uuid}. Te avisaremos cuando termine su revisión.",
    ),
    "invoice_rejected": Template(
        "Tu factura fue rechazada",
        "No pudimos aceptar la factura {sat_uuid}. Revisa el archivo y vuelve a cargarla.",
    ),
}


class EmailSender(Protocol):
    """Contrato: quien envíe correos solo necesita este método (ACS en producción, un doble en pruebas)."""

    def send(self, email: Email) -> None: ...


def build_email(template_name: str, to: str, data: dict[str, str]) -> Email:
    # Una plantilla desconocida lanza error: el mensaje no se puede arreglar reintentando.
    template = TEMPLATES[template_name]
    text = template.body.format(**data)
    # Los datos vienen del exterior: se escapan antes de ir dentro de HTML para que no inyecten etiquetas.
    safe_html = template.body.format(**{key: html.escape(value) for key, value in data.items()})
    return Email(to, template.subject, text, f"<p>{safe_html}</p>")


class AcsEmailSender:
    """Envía con Azure Communication Services. Se autentica con la identidad administrada, sin llaves."""

    def __init__(self, client: EmailClient, sender_address: str) -> None:
        self._client = client
        self._sender_address = sender_address

    def send(self, email: Email) -> None:
        message = {
            # Debe ser una dirección del dominio verificado en ACS (por ejemplo, DoNotReply@<dominio>).
            "senderAddress": self._sender_address,
            "recipients": {"to": [{"address": email.to}]},
            "content": {"subject": email.subject, "plainText": email.plain_text, "html": email.html},
        }
        # begin_send inicia el envío y devuelve un "poller"; result() espera a que ACS lo acepte
        # y lanza excepción si falla (así Service Bus reintenta el mensaje).
        self._client.begin_send(message).result()


def handle_message(body: bytes, sender: EmailSender) -> None:
    """Procesa un mensaje de la cola: arma el correo y lo envía. Si lanza excepción, Service Bus reintenta."""
    message = json.loads(body)
    sender.send(build_email(message["template"], message["to"], message["data"]))

"""Pruebas del envío de correos: no necesitan Azure; ACS se simula con un cliente falso."""

import json

import pytest

from send_email import AcsEmailSender, Email, build_email, handle_message

SAT_UUID = "6c1b9f20-aaaa-4bbb-8ccc-123456789abc"


class FakeSender:
    def __init__(self) -> None:
        self.sent: list[Email] = []

    def send(self, email: Email) -> None:
        self.sent.append(email)


class FakePoller:
    def result(self) -> None:
        return None


class FakeAcsClient:
    def __init__(self) -> None:
        self.messages: list[dict] = []

    def begin_send(self, message: dict) -> FakePoller:
        self.messages.append(message)
        return FakePoller()


def message_body(template: str = "invoice_rejected", **data: str) -> bytes:
    return json.dumps({"template": template, "to": "proveedor@example.com", "data": data or {"sat_uuid": SAT_UUID}}).encode()


# La plantilla se llena con los datos del mensaje y queda en español.
def test_template_is_filled_with_the_message_data():
    email = build_email("invoice_rejected", "proveedor@example.com", {"sat_uuid": SAT_UUID})
    assert email.subject == "Tu factura fue rechazada"
    assert SAT_UUID in email.plain_text
    assert email.to == "proveedor@example.com"


# Un dato con etiquetas no debe llegar como HTML activo al proveedor.
def test_html_body_escapes_untrusted_data():
    email = build_email("invoice_rejected", "proveedor@example.com", {"sat_uuid": "<script>alert(1)</script>"})
    assert "<script>" not in email.html
    assert "&lt;script&gt;" in email.html


# Una plantilla que no existe es un error del mensaje: no se debe adivinar otra.
def test_unknown_template_raises():
    with pytest.raises(KeyError):
        build_email("no_existe", "proveedor@example.com", {})


def test_handle_message_sends_one_email():
    sender = FakeSender()
    handle_message(message_body(), sender)
    assert [email.subject for email in sender.sent] == ["Tu factura fue rechazada"]


# El mensaje que se entrega a ACS tiene la forma que su API espera.
def test_acs_sender_builds_the_payload_acs_expects():
    client = FakeAcsClient()
    AcsEmailSender(client, "DoNotReply@example.azurecomm.net").send(
        Email("proveedor@example.com", "Asunto", "texto", "<p>texto</p>")
    )
    assert client.messages == [
        {
            "senderAddress": "DoNotReply@example.azurecomm.net",
            "recipients": {"to": [{"address": "proveedor@example.com"}]},
            "content": {"subject": "Asunto", "plainText": "texto", "html": "<p>texto</p>"},
        }
    ]

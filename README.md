# Supplier portal: reference implementation

A thin vertical slice of the DIRAM supplier portal, meant to show the architecture as code. One use case runs end to end: a supplier registers an invoice, the file goes straight to Blob Storage, and a malware scan result comes back and updates the invoice.

Source comments are in Spanish on purpose, to explain how the pieces fit together.

Nothing here needs an Azure account or the Azure CLI. SQL Server and the Blob Storage emulator (Azurite) run in Docker.

## What it demonstrates

| Design topic | Where |
| --- | --- |
| Hexagonal modules: domain, ports, service, repository, router | `api/src/portal/modules/invoices/` |
| Row-level security with `SESSION_CONTEXT` and a `SECURITY POLICY` | `api/migrations/001_init.sql`, `api/src/portal/platform/db.py` |
| Context cleared on every unit of work (pooled connections) | `platform/db.py`, `tests/integration/test_row_level_security.py` |
| Direct-to-Blob upload with a create-only SAS (valet key) | `integrations/blob_storage.py` |
| Internal route that needs the `Portal.Internal` role | `platform/auth.py`, `modules/invoices/router.py` |
| Front Door check (`X-Azure-FDID`) | `platform/front_door.py` |
| `Idempotency-Key` on `POST` | `modules/invoices/service.py` |
| RFC 9457 problem documents | `platform/errors.py` |
| Service Bus trigger that only calls the API | `functions/function_app.py`, `functions/scan_results.py` |
| Email through Azure Communication Services, from a queue | `functions/send_email.py`, `functions/function_app.py` |
| WAF policy: DRS 2.1 plus a rule blocking `/v1/internal` | `infra/main.tf` |
| React page: create invoice, upload file, list | `web/src/` |

## Run it

Requirements: Docker, [uv](https://docs.astral.sh/uv/), Node 22+.

```sh
docker compose up -d
export SA_PASSWORD='Dev-Only-Passw0rd!' APP_PASSWORD='App-Dev-Passw0rd!'
cd api && uv run python scripts/migrate.py && uv run python scripts/seed_dev.py
```

`migrate.py` applies the SQL files once to a fresh container. Reset with `docker compose down && docker compose up -d`.

```sh
export PORTAL_ENVIRONMENT=local
export PORTAL_DATABASE_URL="mssql+pymssql://portal_app:$APP_PASSWORD@localhost:14333/portal"
export PORTAL_BLOB_ACCOUNT_NAME=devstoreaccount1
export PORTAL_BLOB_ACCOUNT_URL=http://127.0.0.1:10000/devstoreaccount1
export PORTAL_BLOB_ACCOUNT_KEY='Eby8vdM02xNOcqFlqUwJPLlmEtlCDXJ1OUzFT50uSRZ6IFsuFq2UVErCz4I6tq/K1SZFPTOtr/KBHBeksoGMGw=='   # public Azurite key
uv run uvicorn --factory portal.main:create_app --port 8000
```

In another terminal:

```sh
cd web && cp .env.example .env.local && npm install && npm run dev
```

Open http://localhost:5173, register an invoice with any XML file, then play the scanner's part:

```sh
cd functions && uv run python - <<'PY'
import json, httpx
from scan_results import handle_message
blob_uri = "<blob URI of the invoice: <account url>/invoices/<supplier id>/<sat uuid>.xml>"
event = {"eventType": "Microsoft.Security.MalwareScanningResult",
         "data": {"blobUri": blob_uri, "scanResultType": "No threats found"}}
with httpx.Client(base_url="http://localhost:8000", headers={"authorization": "Bearer dev:app:Portal.Internal"}) as api:
    handle_message(json.dumps(event).encode(), api)
PY
```

Refresh the page: the file now reads "Sin amenazas".

## Sending email

The `send-email` queue carries one JSON message per email. The `on_send_email` function reads it, fills a Spanish template and sends it with Azure Communication Services:

```json
{"template": "invoice_rejected", "to": "proveedor@example.com", "data": {"sat_uuid": "6c1b9f20-aaaa-4bbb-8ccc-123456789abc"}}
```

The function needs three settings: `SERVICE_BUS__fullyQualifiedNamespace`, `ACS_ENDPOINT` and `EMAIL_SENDER` (an address of the domain verified in ACS). It authenticates with its managed identity, with no keys. Nothing in the API enqueues these messages yet; the unit tests show the whole path with a fake ACS client.

## Tests

```sh
cd api && uv run pytest        # domain, row-level security, API against SQL Server and Azurite
cd functions && uv run pytest
cd web && npm run build && npm run lint
cd infra && terraform init -backend=false && terraform validate
```

Integration tests skip themselves when the containers are down. The row-level security tests fail when the policy is switched off, which is what proves they test something.

## What is deliberately not here

- **Authentication.** `DevTokenVerifier` accepts `dev:supplier:<id>` and `dev:app:<role>`. The app refuses to start outside `local`. The Entra External ID session (BFF cookie plus CSRF header) is not built.
- **Zoho, SAT, Graph, outbox, audit log, other modules.** Only `invoices`, reduced to two statuses and one file per invoice.
- **Alembic.** Plain SQL files and a small runner instead.
- **Retries in the function.** It relies on Service Bus redelivery and the dead-letter queue. The design's scheduled copies with exponential backoff and the exception inbox are not built. A blob with no invoice completes the message; any other failure raises.
- **Cursor pagination, `openapi.yaml` generation, import-linter.**

## Not verified against real Azure

- The user-delegation SAS path (used when no account key is set). Only the account-key path ran, against Azurite.
- The Functions host (`func` is not installed here). The handler logic is unit tested; the trigger decorator is only imported.
- Sending a real email: the ACS call shape follows the SDK, but it never ran against a real ACS resource or domain. ACS does not deduplicate, and Service Bus delivers at least once, so a retry can send the same email twice.
- The assumption that the Service Bus message body is the Event Grid event JSON, as `parse_event` expects.
- Terraform ran `validate` only, never `plan` or `apply`. The policy is not yet attached to a Front Door endpoint.
- Passwordless access to Azure SQL. `pymssql` works for the local demo; a managed-identity connection needs a different driver, which is still to be chosen.
- Blob CORS in Azure. Locally `prepare_local_container` sets it; the Terraform for the storage account does not exist yet.

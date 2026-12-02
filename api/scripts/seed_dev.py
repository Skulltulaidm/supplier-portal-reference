"""Crea un proveedor de demostración para probar el portal en local. No usar fuera de desarrollo."""

import os

import pymssql

# Mismo id que usa web/.env.example en el token de desarrollo.
DEMO_SUPPLIER_ID = "11111111-1111-4111-8111-111111111111"

with pymssql.connect(
    os.environ.get("DB_HOST", "localhost"),
    "sa",
    os.environ["SA_PASSWORD"],
    "portal",
    port=int(os.environ.get("DB_PORT", "14333")),
    autocommit=True,
) as conn:
    conn.cursor().execute(
        "IF NOT EXISTS (SELECT 1 FROM dbo.supplier WHERE id = %s) "
        "INSERT INTO dbo.supplier (id, legal_name, tax_id) VALUES (%s, N'Proveedor Demo SA de CV', 'DEMO010101AAA')",
        (DEMO_SUPPLIER_ID, DEMO_SUPPLIER_ID),
    )
print(f"demo supplier ready: dev:supplier:{DEMO_SUPPLIER_ID}")

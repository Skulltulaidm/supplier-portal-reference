import os
import re
from pathlib import Path

import pymssql

MIGRATIONS_DIR = Path(__file__).resolve().parent.parent / "migrations"
DATABASE_NAME = "portal"


# Los archivos .sql separan bloques con una línea "GO" (la entiende sqlcmd, no el controlador de Python):
# aquí se parte el archivo en esos bloques y se ejecuta uno por uno.
def run_batches(cursor: pymssql.Cursor, script: str) -> None:
    for batch in re.split(r"^GO\s*$", script, flags=re.MULTILINE):
        if batch.strip():
            cursor.execute(batch)


def main() -> None:
    host = os.environ.get("DB_HOST", "localhost")
    port = int(os.environ.get("DB_PORT", "14333"))
    admin_password = os.environ["SA_PASSWORD"]
    app_password = os.environ["APP_PASSWORD"]

    # Primero se crea la base (desde master). autocommit: CREATE DATABASE no corre dentro de transacción.
    with pymssql.connect(host, "sa", admin_password, "master", port=port, autocommit=True) as conn:
        cursor = conn.cursor()
        cursor.execute(f"IF DB_ID('{DATABASE_NAME}') IS NULL CREATE DATABASE {DATABASE_NAME}")
        # Igual que Azure SQL: las lecturas no se bloquean con las escrituras.
        cursor.execute(f"ALTER DATABASE {DATABASE_NAME} SET READ_COMMITTED_SNAPSHOT ON WITH ROLLBACK IMMEDIATE")

    # Después se aplican los archivos de migrations/ en orden alfabético.
    with pymssql.connect(host, "sa", admin_password, DATABASE_NAME, port=port, autocommit=True) as conn:
        cursor = conn.cursor()
        for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
            script = path.read_text().replace("{{APP_PASSWORD}}", app_password)
            run_batches(cursor, script)
            print(f"applied {path.name}")


if __name__ == "__main__":
    main()

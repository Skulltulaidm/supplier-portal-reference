-- Esquema aparte para los objetos de seguridad (la función y la política de abajo).
CREATE SCHEMA sec;
GO

-- Proveedores. NEWSEQUENTIALID() genera ids únicos y crecientes (más eficientes como llave primaria).
CREATE TABLE dbo.supplier (
    id uniqueidentifier NOT NULL DEFAULT NEWSEQUENTIALID() PRIMARY KEY,
    legal_name nvarchar(200) NOT NULL,
    tax_id varchar(20) NOT NULL UNIQUE
);

-- Facturas. Las restricciones (UNIQUE, CHECK, FOREIGN KEY) hacen que la base rechace datos
-- inválidos aunque el código tenga un error: es la última línea de defensa.
CREATE TABLE dbo.invoice (
    id uniqueidentifier NOT NULL DEFAULT NEWSEQUENTIALID() PRIMARY KEY,
    supplier_id uniqueidentifier NOT NULL REFERENCES dbo.supplier (id),
    sat_uuid uniqueidentifier NOT NULL UNIQUE,
    total decimal(18, 2) NOT NULL CHECK (total > 0),
    currency char(3) NOT NULL,
    status varchar(20) NOT NULL CHECK (status IN ('received', 'rejected')),
    scan_status varchar(20) NOT NULL CHECK (scan_status IN ('pending', 'clean', 'blocked')),
    blob_name nvarchar(400) NOT NULL UNIQUE,
    -- Se incrementa en cada cambio; permite detectar dos cambios simultáneos (concurrencia optimista).
    version int NOT NULL DEFAULT 1,
    created_at datetimeoffset NOT NULL DEFAULT SYSDATETIMEOFFSET()
);

-- Llaves de idempotencia: recuerdan peticiones ya atendidas para no repetir su efecto en reintentos.
CREATE TABLE dbo.idempotency_key (
    supplier_id uniqueidentifier NOT NULL REFERENCES dbo.supplier (id),
    [key] varchar(100) NOT NULL,
    request_hash char(64) NOT NULL,
    invoice_id uniqueidentifier NOT NULL REFERENCES dbo.invoice (id),
    PRIMARY KEY (supplier_id, [key])
);
GO

-- Regla de seguridad por fila. Devuelve una fila (visible) solo si la factura es del proveedor
-- que hace la consulta, o si quien consulta es el sistema (por ejemplo, el registro del escaneo).
-- El valor sale de SESSION_CONTEXT, que la API fija en cada conexión (ver platform/db.py).
CREATE FUNCTION sec.tenant_predicate(@supplier_id uniqueidentifier)
RETURNS TABLE
WITH SCHEMABINDING
AS
RETURN SELECT 1 AS allowed
WHERE @supplier_id = TRY_CAST(SESSION_CONTEXT(N'supplier_id') AS uniqueidentifier)
   OR TRY_CAST(SESSION_CONTEXT(N'actor_kind') AS nvarchar(20)) = N'system';
GO

-- Aplica la regla a las tablas:
--   FILTER: las consultas (SELECT/UPDATE) solo "ven" las filas permitidas.
--   BLOCK : impide INSERT y UPDATE que dejarían una fila de otro proveedor.
CREATE SECURITY POLICY sec.tenant_isolation
    ADD FILTER PREDICATE sec.tenant_predicate(supplier_id) ON dbo.invoice,
    ADD BLOCK PREDICATE sec.tenant_predicate(supplier_id) ON dbo.invoice AFTER INSERT,
    ADD BLOCK PREDICATE sec.tenant_predicate(supplier_id) ON dbo.invoice AFTER UPDATE,
    ADD FILTER PREDICATE sec.tenant_predicate(supplier_id) ON dbo.idempotency_key,
    ADD BLOCK PREDICATE sec.tenant_predicate(supplier_id) ON dbo.idempotency_key AFTER INSERT
WITH (STATE = ON);
GO

-- Usuario con el que se conecta la API: permisos mínimos y sin DELETE.
-- No puede ser dueño de la base ni sysadmin: a ellos la seguridad por fila no les aplica.
CREATE LOGIN portal_app WITH PASSWORD = '{{APP_PASSWORD}}', CHECK_POLICY = OFF;
CREATE USER portal_app FOR LOGIN portal_app;
GRANT SELECT, INSERT, UPDATE ON dbo.invoice TO portal_app;
GRANT SELECT, INSERT ON dbo.idempotency_key TO portal_app;

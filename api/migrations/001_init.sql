CREATE SCHEMA sec;
GO

CREATE TABLE dbo.supplier (
    id uniqueidentifier NOT NULL DEFAULT NEWSEQUENTIALID() PRIMARY KEY,
    legal_name nvarchar(200) NOT NULL,
    tax_id varchar(20) NOT NULL UNIQUE
);

CREATE TABLE dbo.invoice (
    id uniqueidentifier NOT NULL DEFAULT NEWSEQUENTIALID() PRIMARY KEY,
    supplier_id uniqueidentifier NOT NULL REFERENCES dbo.supplier (id),
    sat_uuid uniqueidentifier NOT NULL UNIQUE,
    total decimal(18, 2) NOT NULL CHECK (total > 0),
    currency char(3) NOT NULL,
    status varchar(20) NOT NULL CHECK (status IN ('received', 'rejected')),
    scan_status varchar(20) NOT NULL CHECK (scan_status IN ('pending', 'clean', 'blocked')),
    blob_name nvarchar(400) NOT NULL UNIQUE,
    version int NOT NULL DEFAULT 1,
    created_at datetimeoffset NOT NULL DEFAULT SYSDATETIMEOFFSET()
);

CREATE TABLE dbo.idempotency_key (
    supplier_id uniqueidentifier NOT NULL REFERENCES dbo.supplier (id),
    [key] varchar(100) NOT NULL,
    request_hash char(64) NOT NULL,
    invoice_id uniqueidentifier NOT NULL REFERENCES dbo.invoice (id),
    PRIMARY KEY (supplier_id, [key])
);
GO

CREATE FUNCTION sec.tenant_predicate(@supplier_id uniqueidentifier)
RETURNS TABLE
WITH SCHEMABINDING
AS
RETURN SELECT 1 AS allowed
WHERE @supplier_id = TRY_CAST(SESSION_CONTEXT(N'supplier_id') AS uniqueidentifier)
   OR TRY_CAST(SESSION_CONTEXT(N'actor_kind') AS nvarchar(20)) = N'system';
GO

CREATE SECURITY POLICY sec.tenant_isolation
    ADD FILTER PREDICATE sec.tenant_predicate(supplier_id) ON dbo.invoice,
    ADD BLOCK PREDICATE sec.tenant_predicate(supplier_id) ON dbo.invoice AFTER INSERT,
    ADD BLOCK PREDICATE sec.tenant_predicate(supplier_id) ON dbo.invoice AFTER UPDATE,
    ADD FILTER PREDICATE sec.tenant_predicate(supplier_id) ON dbo.idempotency_key,
    ADD BLOCK PREDICATE sec.tenant_predicate(supplier_id) ON dbo.idempotency_key AFTER INSERT
WITH (STATE = ON);
GO

CREATE LOGIN portal_app WITH PASSWORD = '{{APP_PASSWORD}}', CHECK_POLICY = OFF;
CREATE USER portal_app FOR LOGIN portal_app;
GRANT SELECT, INSERT, UPDATE ON dbo.invoice TO portal_app;
GRANT SELECT, INSERT ON dbo.idempotency_key TO portal_app;

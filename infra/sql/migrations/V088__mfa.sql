-- Conecta - V088: verificacao em duas etapas (MFA).
-- Aditiva e idempotente. Gerada de rh_api/repositories/mfa_schema.py (um teste garante que coincide).
-- Nao altera dados existentes.

IF OBJECT_ID('dbo.usuarios', 'U') IS NOT NULL AND COL_LENGTH('dbo.usuarios', 'mfa_enabled') IS NULL
    ALTER TABLE dbo.usuarios ADD mfa_enabled BIT NULL;

IF OBJECT_ID('dbo.usuarios', 'U') IS NOT NULL AND COL_LENGTH('dbo.usuarios', 'mfa_secret_encrypted') IS NULL
    ALTER TABLE dbo.usuarios ADD mfa_secret_encrypted NVARCHAR(1000) NULL;

IF OBJECT_ID('dbo.usuarios', 'U') IS NOT NULL AND COL_LENGTH('dbo.usuarios', 'mfa_secret_pendente_encrypted') IS NULL
    ALTER TABLE dbo.usuarios ADD mfa_secret_pendente_encrypted NVARCHAR(1000) NULL;

IF OBJECT_ID('dbo.usuarios', 'U') IS NOT NULL AND COL_LENGTH('dbo.usuarios', 'mfa_exigencia') IS NULL
    ALTER TABLE dbo.usuarios ADD mfa_exigencia NVARCHAR(12) NULL;

IF OBJECT_ID('dbo.usuarios', 'U') IS NOT NULL AND COL_LENGTH('dbo.usuarios', 'mfa_ultimo_passo') IS NULL
    ALTER TABLE dbo.usuarios ADD mfa_ultimo_passo BIGINT NULL;

IF OBJECT_ID('dbo.usuarios', 'U') IS NOT NULL AND COL_LENGTH('dbo.usuarios', 'mfa_falhas') IS NULL
    ALTER TABLE dbo.usuarios ADD mfa_falhas INT NULL;

IF OBJECT_ID('dbo.usuarios', 'U') IS NOT NULL AND COL_LENGTH('dbo.usuarios', 'mfa_bloqueado_ate') IS NULL
    ALTER TABLE dbo.usuarios ADD mfa_bloqueado_ate DATETIME NULL;

IF OBJECT_ID('dbo.usuarios', 'U') IS NOT NULL AND COL_LENGTH('dbo.usuarios', 'mfa_redefinido_em') IS NULL
    ALTER TABLE dbo.usuarios ADD mfa_redefinido_em DATETIME NULL;

IF OBJECT_ID('dbo.usuarios_mfa_recuperacao', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.usuarios_mfa_recuperacao (
        id INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_usuarios_mfa_recuperacao PRIMARY KEY,
        id_usuario INT NOT NULL,
        codigo_hash NVARCHAR(64) NOT NULL,
        usado_em DATETIME NULL,
        criado_em DATETIME NOT NULL CONSTRAINT DF_usuarios_mfa_recuperacao_criado_em DEFAULT GETDATE()
    );
END;

IF OBJECT_ID('dbo.usuarios_mfa_recuperacao', 'U') IS NOT NULL AND NOT EXISTS (
    SELECT 1 FROM sys.indexes WHERE name = 'IX_usuarios_mfa_recuperacao_usuario' AND object_id = OBJECT_ID('dbo.usuarios_mfa_recuperacao'))
    CREATE INDEX IX_usuarios_mfa_recuperacao_usuario ON dbo.usuarios_mfa_recuperacao (id_usuario, codigo_hash);

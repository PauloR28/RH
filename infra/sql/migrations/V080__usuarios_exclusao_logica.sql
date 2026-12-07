-- Conecta - V080: exclusao logica de usuario (status 'Excluido' + excluido_em / excluido_por).
-- Aditiva e idempotente. Gerada de rh_api/repositories/usuarios_status.py (um teste garante que coincide).
-- Nao altera dados: usuarios existentes continuam com o status que tem.

IF OBJECT_ID('dbo.usuarios', 'U') IS NOT NULL AND COL_LENGTH('dbo.usuarios', 'excluido_em') IS NULL
BEGIN
    ALTER TABLE dbo.usuarios ADD excluido_em DATETIME NULL;
END;

IF OBJECT_ID('dbo.usuarios', 'U') IS NOT NULL AND COL_LENGTH('dbo.usuarios', 'excluido_por') IS NULL
BEGIN
    ALTER TABLE dbo.usuarios ADD excluido_por NVARCHAR(180) NULL;
END;

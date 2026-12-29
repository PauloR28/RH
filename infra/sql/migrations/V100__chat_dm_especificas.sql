-- Conecta - Chat: conversa direta 'Pessoas especificas' (V100). Aditiva e idempotente: nao remove nem reescreve dados.
-- Gerada de rh_api/repositories/chat_dm_especificas_schema.py (um teste garante que coincide com o bootstrap runtime).

IF OBJECT_ID('dbo.chat_unidade_config', 'U') IS NOT NULL AND COL_LENGTH('dbo.chat_unidade_config', 'dm_pessoas') IS NULL
BEGIN
    ALTER TABLE dbo.chat_unidade_config ADD dm_pessoas NVARCHAR(MAX) NULL, dm_perfis NVARCHAR(MAX) NULL;
END;

IF OBJECT_ID('dbo.chat_unidade_config', 'U') IS NOT NULL AND NOT EXISTS (SELECT 1 FROM sys.check_constraints WHERE name = 'CK_chat_unidade_config_regra_dm' AND definition LIKE '%especificas%')
BEGIN
    IF EXISTS (SELECT 1 FROM sys.check_constraints WHERE name = 'CK_chat_unidade_config_regra_dm') ALTER TABLE dbo.chat_unidade_config DROP CONSTRAINT CK_chat_unidade_config_regra_dm;
    ALTER TABLE dbo.chat_unidade_config ADD CONSTRAINT CK_chat_unidade_config_regra_dm CHECK (regra_dm IN ('so_supervisor', 'especificas', 'livre', 'desligada'));
END;

-- Conecta - Chat: icone do topo por operacao (V097). Aditiva e idempotente.
-- Gerada de rh_api/repositories/chat_icone_schema.py (um teste garante que coincide com o bootstrap runtime).

IF OBJECT_ID('dbo.chat_unidade_config', 'U') IS NOT NULL AND COL_LENGTH('dbo.chat_unidade_config', 'icone') IS NULL
BEGIN
    ALTER TABLE dbo.chat_unidade_config ADD icone NVARCHAR(30) NULL;
END;

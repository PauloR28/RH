-- Rollback da V077 (Chat, prazo de guarda). Remove so a configuracao e o registro das execucoes;
-- mensagens ja apagadas pela rotina NAO voltam (estao nos arquivos de chat-arquivo, que entram no backup).
IF EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_chat_mensagens_criado_em' AND object_id = OBJECT_ID('dbo.chat_mensagens'))
    DROP INDEX IX_chat_mensagens_criado_em ON dbo.chat_mensagens;
IF OBJECT_ID('dbo.chat_retencao_execucoes', 'U') IS NOT NULL DROP TABLE dbo.chat_retencao_execucoes;
IF OBJECT_ID('dbo.chat_config', 'U') IS NOT NULL DROP TABLE dbo.chat_config;

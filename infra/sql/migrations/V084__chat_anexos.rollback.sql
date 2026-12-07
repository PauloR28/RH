-- Rollback da V074 (Chat, anexos). Recusa se houver anexos; os arquivos ficam na pasta de uploads (subpasta chat).
IF OBJECT_ID('dbo.chat_anexos', 'U') IS NOT NULL AND EXISTS (SELECT 1 FROM dbo.chat_anexos)
    THROW 50000, 'Existem anexos no Chat: remova os dados manualmente antes do rollback.', 1;
IF OBJECT_ID('dbo.chat_anexos', 'U') IS NOT NULL DROP TABLE dbo.chat_anexos;

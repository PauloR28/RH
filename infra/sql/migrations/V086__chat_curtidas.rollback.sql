-- Rollback da V076 (Chat, curtidas). Recusa se houver curtidas (sao confirmacoes de leitura).
IF OBJECT_ID('dbo.chat_curtidas', 'U') IS NOT NULL AND EXISTS (SELECT 1 FROM dbo.chat_curtidas)
    THROW 50000, 'Existem confirmacoes de leitura no Chat: exporte/remova os dados manualmente antes do rollback.', 1;
IF OBJECT_ID('dbo.chat_curtidas', 'U') IS NOT NULL DROP TABLE dbo.chat_curtidas;

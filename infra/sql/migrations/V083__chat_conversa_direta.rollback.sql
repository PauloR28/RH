-- Rollback da V075 (Chat, conversa direta). Recusa se houver DM; volta a restricao de tipo da V072.
IF OBJECT_ID('dbo.chat_canais', 'U') IS NOT NULL AND EXISTS (SELECT 1 FROM dbo.chat_canais WHERE tipo = 'direta')
    THROW 50000, 'Existem conversas diretas no Chat: remova os dados manualmente antes do rollback.', 1;
IF OBJECT_ID('dbo.chat_canal_membros', 'U') IS NOT NULL DROP TABLE dbo.chat_canal_membros;
IF OBJECT_ID('dbo.chat_unidade_config', 'U') IS NOT NULL DROP TABLE dbo.chat_unidade_config;
IF OBJECT_ID('dbo.CK_chat_canais_tipo', 'C') IS NOT NULL ALTER TABLE dbo.chat_canais DROP CONSTRAINT CK_chat_canais_tipo;
IF OBJECT_ID('dbo.chat_canais', 'U') IS NOT NULL
    ALTER TABLE dbo.chat_canais ADD CONSTRAINT CK_chat_canais_tipo CHECK (tipo IN ('conversa', 'comunicados'));

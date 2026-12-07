-- Rollback da V072 (Chat interno). Recusa se houver mensagens; remove tabelas, permissoes chat.* e a funcao Chat.
IF OBJECT_ID('dbo.chat_mensagens', 'U') IS NOT NULL AND EXISTS (SELECT 1 FROM dbo.chat_mensagens)
    THROW 50000, 'Existem mensagens no Chat: exporte/remova os dados manualmente antes do rollback.', 1;
IF OBJECT_ID('dbo.chat_leitura', 'U') IS NOT NULL DROP TABLE dbo.chat_leitura;
IF OBJECT_ID('dbo.chat_mensagens', 'U') IS NOT NULL DROP TABLE dbo.chat_mensagens;
IF OBJECT_ID('dbo.chat_canais', 'U') IS NOT NULL DROP TABLE dbo.chat_canais;
IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL DELETE FROM dbo.perfil_permissoes WHERE chave_permissao LIKE 'chat.%';
IF OBJECT_ID('dbo.acesso_excecoes', 'U') IS NOT NULL DELETE FROM dbo.acesso_excecoes WHERE chave_permissao LIKE 'chat.%';
IF OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL DELETE FROM dbo.permissoes WHERE chave LIKE 'chat.%';
IF OBJECT_ID('dbo.modulos_funcoes', 'U') IS NOT NULL DELETE FROM dbo.modulos_funcoes WHERE funcao = 'chat';
IF OBJECT_ID('dbo.operacoes_modulos', 'U') IS NOT NULL DELETE FROM dbo.operacoes_modulos WHERE funcao = 'chat';

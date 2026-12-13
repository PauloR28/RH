-- Rollback da V094 (Chat: moderacao). Canais e mensagens ficam; perde-se o registro de canal fechado e de quem excluiu.
IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL DELETE FROM dbo.perfil_permissoes WHERE chave_permissao IN ('chat.exportar', 'chat.moderar');
IF OBJECT_ID('dbo.acesso_excecoes', 'U') IS NOT NULL DELETE FROM dbo.acesso_excecoes WHERE chave_permissao IN ('chat.exportar', 'chat.moderar');
IF OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL DELETE FROM dbo.permissoes WHERE chave IN ('chat.exportar', 'chat.moderar');
IF COL_LENGTH('dbo.chat_mensagens', 'apagado_por') IS NOT NULL ALTER TABLE dbo.chat_mensagens DROP COLUMN apagado_por;
IF COL_LENGTH('dbo.chat_canais', 'fechado_por') IS NOT NULL ALTER TABLE dbo.chat_canais DROP COLUMN fechado_por;
IF COL_LENGTH('dbo.chat_canais', 'fechado_em') IS NOT NULL ALTER TABLE dbo.chat_canais DROP COLUMN fechado_em;

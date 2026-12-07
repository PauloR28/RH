-- Rollback da V089 (Chat: canais pela lideranca). Os canais e mensagens ficam; perde-se apenas o registro de quem criou.
IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL DELETE FROM dbo.perfil_permissoes WHERE chave_permissao IN ('chat.canais.criar', 'chat.canais.proprios');
IF OBJECT_ID('dbo.acesso_excecoes', 'U') IS NOT NULL DELETE FROM dbo.acesso_excecoes WHERE chave_permissao IN ('chat.canais.criar', 'chat.canais.proprios');
IF OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL DELETE FROM dbo.permissoes WHERE chave IN ('chat.canais.criar', 'chat.canais.proprios');
IF COL_LENGTH('dbo.chat_canais', 'criado_por_id') IS NOT NULL ALTER TABLE dbo.chat_canais DROP COLUMN criado_por_id;

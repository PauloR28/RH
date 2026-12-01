-- Rollback da V073 (Chat, Etapa 2). Remove o historico de edicoes e as colunas novas de chat_canais.
IF OBJECT_ID('dbo.chat_mensagens_historico', 'U') IS NOT NULL DROP TABLE dbo.chat_mensagens_historico;
IF OBJECT_ID('dbo.DF_chat_canais_padrao', 'D') IS NOT NULL ALTER TABLE dbo.chat_canais DROP CONSTRAINT DF_chat_canais_padrao;
IF OBJECT_ID('dbo.DF_chat_canais_permite_anexos', 'D') IS NOT NULL ALTER TABLE dbo.chat_canais DROP CONSTRAINT DF_chat_canais_permite_anexos;
IF COL_LENGTH('dbo.chat_canais', 'atualizado_por') IS NOT NULL ALTER TABLE dbo.chat_canais DROP COLUMN atualizado_por;
IF COL_LENGTH('dbo.chat_canais', 'atualizado_em') IS NOT NULL ALTER TABLE dbo.chat_canais DROP COLUMN atualizado_em;
IF COL_LENGTH('dbo.chat_canais', 'arquivado_por') IS NOT NULL ALTER TABLE dbo.chat_canais DROP COLUMN arquivado_por;
IF COL_LENGTH('dbo.chat_canais', 'arquivado_em') IS NOT NULL ALTER TABLE dbo.chat_canais DROP COLUMN arquivado_em;
IF COL_LENGTH('dbo.chat_canais', 'padrao') IS NOT NULL ALTER TABLE dbo.chat_canais DROP COLUMN padrao;
IF COL_LENGTH('dbo.chat_canais', 'permite_anexos') IS NOT NULL ALTER TABLE dbo.chat_canais DROP COLUMN permite_anexos;
IF COL_LENGTH('dbo.chat_canais', 'quem_ve') IS NOT NULL ALTER TABLE dbo.chat_canais DROP COLUMN quem_ve;

-- Rollback da V097. Se perde so a escolha do icone (volta ao padrao).
IF COL_LENGTH('dbo.chat_unidade_config', 'icone') IS NOT NULL ALTER TABLE dbo.chat_unidade_config DROP COLUMN icone;

-- Rollback da V100. Unidades em 'especificas' voltam a 'so_supervisor' e se perde so a lista de pessoas/cargos escolhidos.
IF OBJECT_ID('dbo.chat_unidade_config', 'U') IS NOT NULL
BEGIN
    UPDATE dbo.chat_unidade_config SET regra_dm = 'so_supervisor' WHERE regra_dm = 'especificas';
    IF EXISTS (SELECT 1 FROM sys.check_constraints WHERE name = 'CK_chat_unidade_config_regra_dm') ALTER TABLE dbo.chat_unidade_config DROP CONSTRAINT CK_chat_unidade_config_regra_dm;
    ALTER TABLE dbo.chat_unidade_config ADD CONSTRAINT CK_chat_unidade_config_regra_dm CHECK (regra_dm IN ('so_supervisor', 'livre', 'desligada'));
    IF COL_LENGTH('dbo.chat_unidade_config', 'dm_pessoas') IS NOT NULL ALTER TABLE dbo.chat_unidade_config DROP COLUMN dm_pessoas, dm_perfis;
END;

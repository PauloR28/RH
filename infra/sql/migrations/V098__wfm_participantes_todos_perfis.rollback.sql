-- Rollback da V098. Remove a coluna aditiva (a opcao 'todos os perfis' das escalas e perdida).
IF COL_LENGTH('dbo.wfm_operacao_config', 'participantes_todos_perfis') IS NOT NULL
BEGIN
    ALTER TABLE dbo.wfm_operacao_config DROP CONSTRAINT DF_wfm_operacao_config_part_todos;
    ALTER TABLE dbo.wfm_operacao_config DROP COLUMN participantes_todos_perfis;
END;

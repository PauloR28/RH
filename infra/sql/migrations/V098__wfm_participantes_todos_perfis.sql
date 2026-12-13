-- Conecta - WFM V098: escala sem restricao de perfil dos participantes (opcional por escala).
-- Aditiva e idempotente. Gerada de rh_api/repositories/wfm_schema_v098.py (um teste garante que coincide com o bootstrap).

IF OBJECT_ID('dbo.wfm_operacao_config', 'U') IS NOT NULL AND COL_LENGTH('dbo.wfm_operacao_config', 'participantes_todos_perfis') IS NULL
BEGIN
    ALTER TABLE dbo.wfm_operacao_config ADD participantes_todos_perfis BIT NOT NULL CONSTRAINT DF_wfm_operacao_config_part_todos DEFAULT 0;
END;

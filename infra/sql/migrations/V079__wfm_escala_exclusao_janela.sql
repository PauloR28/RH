-- Conecta - WFM V079: janela de 15 dias para restaurar escala excluida (excluida_em / excluida_por) e permissao wfm.escala.restaurar.
-- Aditiva e idempotente. Gerada de rh_api/repositories/wfm_schema.py. Nao altera dados existentes:
-- escalas ja excluidas ficam com excluida_em NULL (o restaurar usa atualizado_em como data da exclusao).

IF OBJECT_ID('dbo.wfm_operacao_config', 'U') IS NOT NULL AND COL_LENGTH('dbo.wfm_operacao_config', 'excluida_em') IS NULL
BEGIN
    ALTER TABLE dbo.wfm_operacao_config ADD excluida_em DATETIME2(0) NULL;
END;

IF OBJECT_ID('dbo.wfm_operacao_config', 'U') IS NOT NULL AND COL_LENGTH('dbo.wfm_operacao_config', 'excluida_por') IS NULL
BEGIN
    ALTER TABLE dbo.wfm_operacao_config ADD excluida_por NVARCHAR(180) NULL;
END;

IF OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL
BEGIN
    IF NOT EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = 'wfm.escala.restaurar')
        INSERT INTO dbo.permissoes (chave, modulo, descricao, critica, criado_em)
        VALUES ('wfm.escala.restaurar', N'WFM', N'Restaurar uma escala exclu' + NCHAR(237) + N'da em at' + NCHAR(233) + N' 15 dias (somente perfis da Tecnologia).', 1, GETDATE());
END;

IF COL_LENGTH('dbo.permissoes', 'modulo_dono') IS NOT NULL
    EXEC(N'UPDATE dbo.permissoes SET modulo_dono = ''operacao'', abre_modulo = 0 WHERE chave = ''wfm.escala.restaurar'' AND modulo_dono IS NULL;');

IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL AND OBJECT_ID('dbo.perfis', 'U') IS NOT NULL AND OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL
BEGIN
    IF EXISTS (SELECT 1 FROM dbo.perfis WHERE id_perfil = 'administrador')
       AND EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = 'wfm.escala.restaurar')
       AND NOT EXISTS (SELECT 1 FROM dbo.perfil_permissoes WHERE id_perfil = 'administrador' AND chave_permissao = 'wfm.escala.restaurar')
        INSERT INTO dbo.perfil_permissoes (id_perfil, chave_permissao, permitido, criado_em, atualizado_em)
        VALUES ('administrador', 'wfm.escala.restaurar', 1, GETDATE(), GETDATE());
END;

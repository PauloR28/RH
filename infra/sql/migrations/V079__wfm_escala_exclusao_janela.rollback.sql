-- Rollback da V079. Remove a permissao e as colunas excluida_em/excluida_por (a exclusao logica excluida/ativa continua como esta).
-- ATENCAO: perde-se a data/autor da exclusao; escalas excluidas deixam de poder ser restauradas pela tela.
IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL DELETE FROM dbo.perfil_permissoes WHERE chave_permissao IN ('wfm.escala.restaurar');
IF OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL DELETE FROM dbo.permissoes WHERE chave IN ('wfm.escala.restaurar');
IF OBJECT_ID('dbo.wfm_operacao_config', 'U') IS NOT NULL AND COL_LENGTH('dbo.wfm_operacao_config', 'excluida_em') IS NOT NULL
    ALTER TABLE dbo.wfm_operacao_config DROP COLUMN excluida_em;
IF OBJECT_ID('dbo.wfm_operacao_config', 'U') IS NOT NULL AND COL_LENGTH('dbo.wfm_operacao_config', 'excluida_por') IS NOT NULL
    ALTER TABLE dbo.wfm_operacao_config DROP COLUMN excluida_por;

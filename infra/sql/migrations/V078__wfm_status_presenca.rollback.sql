-- Rollback da V078. Remove a permissao e o cadastro de status personalizados.
-- ATENCAO: lancamentos em dbo.wfm_presencas com codigo personalizado continuam gravados, mas deixam de ter
-- sigla/categoria (as telas mostram o codigo e as contas os ignoram). Exporte a tabela antes, se for o caso.
IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL DELETE FROM dbo.perfil_permissoes WHERE chave_permissao IN ('wfm.presenca_status.editar');
IF OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL DELETE FROM dbo.permissoes WHERE chave IN ('wfm.presenca_status.editar');
IF OBJECT_ID('dbo.wfm_presenca_status', 'U') IS NOT NULL DROP TABLE dbo.wfm_presenca_status;

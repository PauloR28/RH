-- Rollback da V081. Remove a permissao e a tabela de desligamentos.
-- ATENCAO: perde-se o registro dos desligamentos (quem/quando/confirmacao). Os TO lancados em dbo.wfm_presencas e os
-- perfis ja desativados continuam como estao; a trava de reativacao deixa de existir. Exporte a tabela antes, se for o caso.
IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL DELETE FROM dbo.perfil_permissoes WHERE chave_permissao IN ('wfm.turnover.registrar');
IF OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL DELETE FROM dbo.permissoes WHERE chave IN ('wfm.turnover.registrar');
IF OBJECT_ID('dbo.usuarios_desligamento', 'U') IS NOT NULL DROP TABLE dbo.usuarios_desligamento;

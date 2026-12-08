-- Rollback da V092. APAGA as provas cadastradas e o historico de chamadas por modulo: exporte antes.
-- Voltar o codigo antes: a versao nova le as tabelas.
IF OBJECT_ID('dbo.treinamentos_chamadas', 'U') IS NOT NULL DROP TABLE dbo.treinamentos_chamadas;
IF OBJECT_ID('dbo.treinamentos_provas', 'U') IS NOT NULL DROP TABLE dbo.treinamentos_provas;

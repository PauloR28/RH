-- Rollback da V080. Remove excluido_em / excluido_por.
-- ATENCAO: usuarios com status 'Excluido' continuam assim (sem data/autor da exclusao). Para voltar ao
-- comportamento anterior, reative-os ou troque o status para 'Inativo' ANTES de reverter o codigo.

IF OBJECT_ID('dbo.usuarios', 'U') IS NOT NULL AND COL_LENGTH('dbo.usuarios', 'excluido_em') IS NOT NULL
    ALTER TABLE dbo.usuarios DROP COLUMN excluido_em;
IF OBJECT_ID('dbo.usuarios', 'U') IS NOT NULL AND COL_LENGTH('dbo.usuarios', 'excluido_por') IS NOT NULL
    ALTER TABLE dbo.usuarios DROP COLUMN excluido_por;

-- Rollback da V091. Perde apenas a marcacao "Apenas documento complementar"; textos e anexos ficam.
-- Voltar o codigo antes: a versao nova le a coluna.

IF COL_LENGTH('dbo.trilhas_onboarding_itens', 'apenas_documento') IS NOT NULL
    ALTER TABLE dbo.trilhas_onboarding_itens DROP COLUMN apenas_documento;

-- Conecta - Treinamentos: modulo "Apenas documento complementar" (V091). Aditiva e idempotente.

IF OBJECT_ID('dbo.trilhas_onboarding_itens', 'U') IS NOT NULL
   AND COL_LENGTH('dbo.trilhas_onboarding_itens', 'apenas_documento') IS NULL
    ALTER TABLE dbo.trilhas_onboarding_itens ADD apenas_documento BIT NULL;

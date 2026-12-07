-- Rollback da V088. Volte antes a versao anterior da aplicacao.
-- ATENCAO: perdem-se os codigos de recuperacao e as decisoes do TI (exigir/dispensar). mfa_enabled e
-- mfa_secret_encrypted ja existiam antes (V001) e ficam como estao.
IF OBJECT_ID('dbo.usuarios_mfa_recuperacao', 'U') IS NOT NULL DROP TABLE dbo.usuarios_mfa_recuperacao;

IF COL_LENGTH('dbo.usuarios', 'mfa_secret_pendente_encrypted') IS NOT NULL ALTER TABLE dbo.usuarios DROP COLUMN mfa_secret_pendente_encrypted;
IF COL_LENGTH('dbo.usuarios', 'mfa_exigencia') IS NOT NULL ALTER TABLE dbo.usuarios DROP COLUMN mfa_exigencia;
IF COL_LENGTH('dbo.usuarios', 'mfa_ultimo_passo') IS NOT NULL ALTER TABLE dbo.usuarios DROP COLUMN mfa_ultimo_passo;
IF COL_LENGTH('dbo.usuarios', 'mfa_falhas') IS NOT NULL ALTER TABLE dbo.usuarios DROP COLUMN mfa_falhas;
IF COL_LENGTH('dbo.usuarios', 'mfa_bloqueado_ate') IS NOT NULL ALTER TABLE dbo.usuarios DROP COLUMN mfa_bloqueado_ate;
IF COL_LENGTH('dbo.usuarios', 'mfa_redefinido_em') IS NOT NULL ALTER TABLE dbo.usuarios DROP COLUMN mfa_redefinido_em;

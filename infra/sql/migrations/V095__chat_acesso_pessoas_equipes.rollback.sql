-- Rollback da V095. Canais e mensagens ficam; canais que dependiam de pessoas/equipes escolhidas passam a valer so
-- pelos cargos que ja estavam gravados (podem ficar sem ninguem ate alguem editar o canal).
IF OBJECT_ID('dbo.chat_canal_acesso', 'U') IS NOT NULL DROP TABLE dbo.chat_canal_acesso;

-- Rollback da V096. Mensagens ficam; so se perde o registro de quem foi marcado (o texto "@Nome" continua escrito).
IF OBJECT_ID('dbo.chat_mensagem_mencoes', 'U') IS NOT NULL DROP TABLE dbo.chat_mensagem_mencoes;

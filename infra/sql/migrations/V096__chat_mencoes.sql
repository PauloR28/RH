-- Conecta - Chat: marcar pessoas com @ (V096). Aditiva e idempotente.
-- Gerada de rh_api/repositories/chat_mencoes_schema.py (um teste garante que coincide com o bootstrap runtime).

IF OBJECT_ID('dbo.chat_mensagem_mencoes', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.chat_mensagem_mencoes (
        id_mensagem BIGINT NOT NULL CONSTRAINT FK_chat_mencoes_mensagem REFERENCES dbo.chat_mensagens(id_mensagem),
        id_usuario INT NOT NULL,
        criado_em DATETIME2(0) NOT NULL CONSTRAINT DF_chat_mencoes_criado_em DEFAULT SYSUTCDATETIME(),
        CONSTRAINT PK_chat_mensagem_mencoes PRIMARY KEY (id_mensagem, id_usuario)
    );
    CREATE INDEX IX_chat_mencoes_usuario ON dbo.chat_mensagem_mencoes (id_usuario, id_mensagem);
END;

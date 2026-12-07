-- Conecta - Chat interno, Etapa 5 (V076): curtir = li e relatorio de leitura. Aditiva e idempotente.
-- Gerada de rh_api/repositories/chat_schema_v076.py (um teste garante que coincide com o bootstrap runtime).
-- chat_curtidas: 1 linha por (mensagem, pessoa); primeira_leitura_em nunca muda (descurtir nao apaga a leitura).

IF OBJECT_ID('dbo.chat_curtidas', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.chat_curtidas (
        id_mensagem BIGINT NOT NULL CONSTRAINT FK_chat_curtidas_mensagem REFERENCES dbo.chat_mensagens(id_mensagem),
        usuario NVARCHAR(180) NOT NULL,
        id_usuario INT NULL,
        ativo BIT NOT NULL CONSTRAINT DF_chat_curtidas_ativo DEFAULT 1,
        primeira_leitura_em DATETIME2(0) NOT NULL CONSTRAINT DF_chat_curtidas_primeira DEFAULT SYSUTCDATETIME(),
        curtido_em DATETIME2(0) NOT NULL CONSTRAINT DF_chat_curtidas_curtido_em DEFAULT SYSUTCDATETIME(),
        descurtido_em DATETIME2(0) NULL,
        CONSTRAINT PK_chat_curtidas PRIMARY KEY (id_mensagem, usuario)
    );
END;

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_chat_curtidas_usuario' AND object_id = OBJECT_ID('dbo.chat_curtidas'))
BEGIN
    CREATE INDEX IX_chat_curtidas_usuario ON dbo.chat_curtidas(usuario, ativo) INCLUDE (id_mensagem);
END;

-- Conecta - Chat interno, Etapa 3 (V074): anexos. Aditiva e idempotente: nao altera nem remove dados existentes.
-- Gerada de rh_api/repositories/chat_schema_v074.py (um teste garante que coincide com o bootstrap runtime).
-- chat_anexos: metadados do arquivo (o arquivo fica fora do banco), SHA-256 e situacao da analise antivirus.

IF OBJECT_ID('dbo.chat_anexos', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.chat_anexos (
        id_anexo BIGINT IDENTITY(1,1) NOT NULL CONSTRAINT PK_chat_anexos PRIMARY KEY,
        id_mensagem BIGINT NOT NULL CONSTRAINT FK_chat_anexos_mensagem REFERENCES dbo.chat_mensagens(id_mensagem),
        nome_original NVARCHAR(255) NOT NULL,
        chave NVARCHAR(300) NOT NULL,
        mime NVARCHAR(120) NOT NULL,
        tamanho INT NOT NULL,
        sha256 CHAR(64) NOT NULL,
        situacao NVARCHAR(12) NOT NULL CONSTRAINT DF_chat_anexos_situacao DEFAULT 'analise',
        analise_detalhe NVARCHAR(400) NULL,
        analisado_em DATETIME2(0) NULL,
        criado_em DATETIME2(0) NOT NULL CONSTRAINT DF_chat_anexos_criado_em DEFAULT SYSUTCDATETIME(),
        CONSTRAINT CK_chat_anexos_situacao CHECK (situacao IN ('analise', 'liberado', 'bloqueado'))
    );
END;

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_chat_anexos_mensagem' AND object_id = OBJECT_ID('dbo.chat_anexos'))
BEGIN
    CREATE INDEX IX_chat_anexos_mensagem ON dbo.chat_anexos(id_mensagem);
END;

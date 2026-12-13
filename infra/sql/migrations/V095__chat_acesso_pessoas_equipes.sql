-- Conecta - Chat: quem ve e quem envia por pessoa e por equipe (V095). Aditiva e idempotente.
-- Gerada de rh_api/repositories/chat_acesso_schema.py (um teste garante que coincide com o bootstrap runtime).

IF OBJECT_ID('dbo.chat_canal_acesso', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.chat_canal_acesso (
        id_canal INT NOT NULL CONSTRAINT FK_chat_canal_acesso_canal REFERENCES dbo.chat_canais(id_canal),
        papel NVARCHAR(5) NOT NULL,
        tipo NVARCHAR(6) NOT NULL,
        ref INT NOT NULL,
        criado_por NVARCHAR(180) NULL,
        criado_em DATETIME2(0) NOT NULL CONSTRAINT DF_chat_canal_acesso_criado_em DEFAULT SYSUTCDATETIME(),
        CONSTRAINT PK_chat_canal_acesso PRIMARY KEY (id_canal, papel, tipo, ref),
        CONSTRAINT CK_chat_canal_acesso_papel CHECK (papel IN ('ve', 'envia')),
        CONSTRAINT CK_chat_canal_acesso_tipo CHECK (tipo IN ('pessoa', 'equipe'))
    );
END;

-- Conecta - Chat interno, Etapa 7 (V077): prazo de guarda das mensagens (LGPD). Aditiva e idempotente.
-- Gerada de rh_api/repositories/chat_schema_v077.py (um teste garante que coincide com o bootstrap runtime).
-- chat_config: 1 linha, prazo padrao 4 meses. chat_retencao_execucoes: registro sem conteudo de cada execucao.

IF OBJECT_ID('dbo.chat_config', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.chat_config (
        id TINYINT NOT NULL CONSTRAINT PK_chat_config PRIMARY KEY,
        retencao_meses INT NOT NULL CONSTRAINT DF_chat_config_retencao DEFAULT 4,
        atualizado_por NVARCHAR(180) NULL,
        atualizado_em DATETIME2(0) NOT NULL CONSTRAINT DF_chat_config_atualizado_em DEFAULT SYSUTCDATETIME(),
        CONSTRAINT CK_chat_config_id CHECK (id = 1),
        CONSTRAINT CK_chat_config_retencao CHECK (retencao_meses IN (2, 4, 6, 12))
    );
END;

IF NOT EXISTS (SELECT 1 FROM dbo.chat_config WHERE id = 1)
BEGIN
    INSERT INTO dbo.chat_config (id, retencao_meses) VALUES (1, 4);
END;

IF OBJECT_ID('dbo.chat_retencao_execucoes', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.chat_retencao_execucoes (
        id_execucao INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_chat_retencao_execucoes PRIMARY KEY,
        executado_em DATETIME2(0) NOT NULL CONSTRAINT DF_chat_retencao_exec_em DEFAULT SYSUTCDATETIME(),
        retencao_meses INT NOT NULL,
        corte DATETIME2(0) NOT NULL,
        mensagens INT NOT NULL CONSTRAINT DF_chat_retencao_exec_msg DEFAULT 0,
        anexos INT NOT NULL CONSTRAINT DF_chat_retencao_exec_anx DEFAULT 0,
        arquivos NVARCHAR(1000) NULL,
        situacao NVARCHAR(8) NOT NULL,
        detalhe NVARCHAR(400) NULL,
        CONSTRAINT CK_chat_retencao_exec_situacao CHECK (situacao IN ('ok', 'falha'))
    );
END;

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_chat_mensagens_criado_em' AND object_id = OBJECT_ID('dbo.chat_mensagens'))
BEGIN
    CREATE INDEX IX_chat_mensagens_criado_em ON dbo.chat_mensagens(criado_em) INCLUDE (id_canal);
END;

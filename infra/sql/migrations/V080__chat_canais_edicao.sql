-- Conecta - Chat interno, Etapa 2 (V073). Aditiva e idempotente: nao altera nem remove dados existentes.
-- Gerada de rh_api/repositories/chat_schema_v073.py (um teste garante que coincide com o bootstrap runtime).
-- chat_canais: quem_ve (perfis), permite_anexos, padrao (canal Geral), arquivamento e ultima alteracao;
-- chat_mensagens_historico: versao anterior de cada edicao. Depende da V072.

IF OBJECT_ID('dbo.chat_canais', 'U') IS NOT NULL AND COL_LENGTH('dbo.chat_canais', 'quem_ve') IS NULL
    ALTER TABLE dbo.chat_canais ADD quem_ve NVARCHAR(400) NULL;

IF OBJECT_ID('dbo.chat_canais', 'U') IS NOT NULL AND COL_LENGTH('dbo.chat_canais', 'permite_anexos') IS NULL
    ALTER TABLE dbo.chat_canais ADD permite_anexos BIT NOT NULL CONSTRAINT DF_chat_canais_permite_anexos DEFAULT 1;

IF OBJECT_ID('dbo.chat_canais', 'U') IS NOT NULL AND COL_LENGTH('dbo.chat_canais', 'padrao') IS NULL
    ALTER TABLE dbo.chat_canais ADD padrao BIT NOT NULL CONSTRAINT DF_chat_canais_padrao DEFAULT 0;

IF OBJECT_ID('dbo.chat_canais', 'U') IS NOT NULL AND COL_LENGTH('dbo.chat_canais', 'arquivado_em') IS NULL
    ALTER TABLE dbo.chat_canais ADD arquivado_em DATETIME2(0) NULL;

IF OBJECT_ID('dbo.chat_canais', 'U') IS NOT NULL AND COL_LENGTH('dbo.chat_canais', 'arquivado_por') IS NULL
    ALTER TABLE dbo.chat_canais ADD arquivado_por NVARCHAR(180) NULL;

IF OBJECT_ID('dbo.chat_canais', 'U') IS NOT NULL AND COL_LENGTH('dbo.chat_canais', 'atualizado_em') IS NULL
    ALTER TABLE dbo.chat_canais ADD atualizado_em DATETIME2(0) NULL;

IF OBJECT_ID('dbo.chat_canais', 'U') IS NOT NULL AND COL_LENGTH('dbo.chat_canais', 'atualizado_por') IS NULL
    ALTER TABLE dbo.chat_canais ADD atualizado_por NVARCHAR(180) NULL;

IF OBJECT_ID('dbo.chat_mensagens_historico', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.chat_mensagens_historico (
        id_historico BIGINT IDENTITY(1,1) NOT NULL CONSTRAINT PK_chat_mensagens_historico PRIMARY KEY,
        id_mensagem BIGINT NOT NULL CONSTRAINT FK_chat_historico_mensagem REFERENCES dbo.chat_mensagens(id_mensagem),
        texto_anterior NVARCHAR(4000) NOT NULL,
        editado_por NVARCHAR(180) NOT NULL,
        editado_em DATETIME2(3) NOT NULL CONSTRAINT DF_chat_historico_editado_em DEFAULT SYSUTCDATETIME()
    );
END;

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_chat_historico_mensagem' AND object_id = OBJECT_ID('dbo.chat_mensagens_historico'))
BEGIN
    CREATE INDEX IX_chat_historico_mensagem ON dbo.chat_mensagens_historico(id_mensagem, id_historico);
END;

IF OBJECT_ID('dbo.chat_canais', 'U') IS NOT NULL AND COL_LENGTH('dbo.chat_canais', 'padrao') IS NOT NULL
    EXEC(N'UPDATE dbo.chat_canais SET padrao = 1 WHERE nome = N''Geral'' AND criado_por = N''V072'' AND padrao = 0;');

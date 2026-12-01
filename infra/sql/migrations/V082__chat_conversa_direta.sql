-- Conecta - Chat interno, Etapa 4 (V075): conversa direta (DM). Aditiva e idempotente: nao remove dados.
-- Gerada de rh_api/repositories/chat_schema_v075.py (um teste garante que coincide com o bootstrap runtime).
-- chat_unidade_config (regra de DM por Unidade, padrao so_supervisor), chat_canal_membros (as 2 pessoas da DM)
-- e o tipo 'direta' aceito em chat_canais. Depende da V072.

IF OBJECT_ID('dbo.chat_unidade_config', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.chat_unidade_config (
        unidade NVARCHAR(60) NOT NULL CONSTRAINT PK_chat_unidade_config PRIMARY KEY,
        regra_dm NVARCHAR(16) NOT NULL CONSTRAINT DF_chat_unidade_config_regra_dm DEFAULT 'so_supervisor',
        atualizado_por NVARCHAR(180) NULL,
        atualizado_em DATETIME2(0) NOT NULL CONSTRAINT DF_chat_unidade_config_atualizado_em DEFAULT SYSUTCDATETIME(),
        CONSTRAINT CK_chat_unidade_config_regra_dm CHECK (regra_dm IN ('so_supervisor', 'livre', 'desligada'))
    );
END;

IF OBJECT_ID('dbo.chat_canal_membros', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.chat_canal_membros (
        id_canal INT NOT NULL CONSTRAINT FK_chat_canal_membros_canal REFERENCES dbo.chat_canais(id_canal),
        id_usuario INT NOT NULL,
        login NVARCHAR(180) NOT NULL,
        criado_em DATETIME2(0) NOT NULL CONSTRAINT DF_chat_canal_membros_criado_em DEFAULT SYSUTCDATETIME(),
        CONSTRAINT PK_chat_canal_membros PRIMARY KEY (id_canal, id_usuario)
    );
END;

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_chat_canal_membros_usuario' AND object_id = OBJECT_ID('dbo.chat_canal_membros'))
BEGIN
    CREATE INDEX IX_chat_canal_membros_usuario ON dbo.chat_canal_membros(id_usuario, id_canal);
END;

IF OBJECT_ID('dbo.chat_canais', 'U') IS NOT NULL AND NOT EXISTS (SELECT 1 FROM sys.check_constraints WHERE name = 'CK_chat_canais_tipo' AND definition LIKE '%direta%')
BEGIN
    IF OBJECT_ID('dbo.CK_chat_canais_tipo', 'C') IS NOT NULL ALTER TABLE dbo.chat_canais DROP CONSTRAINT CK_chat_canais_tipo;
    ALTER TABLE dbo.chat_canais ADD CONSTRAINT CK_chat_canais_tipo CHECK (tipo IN ('conversa', 'comunicados', 'direta'));
END;

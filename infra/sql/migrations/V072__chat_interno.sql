-- Conecta - Chat interno, Etapa 1 (V072). Aditiva e idempotente: nao altera nem remove dados existentes.
-- Gerada de rh_api/repositories/chat_schema.py (um teste garante que coincide com o bootstrap runtime).
-- Tabelas chat_canais, chat_mensagens e chat_leitura (datas em UTC), canal Geral para cada Unidade ativa,
-- permissoes chat.* e o valor inicial dos perfis, inseridos apenas quando faltam (nunca sobrescreve Perfis e Permissoes).

IF OBJECT_ID('dbo.chat_canais', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.chat_canais (
        id_canal INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_chat_canais PRIMARY KEY,
        unidade NVARCHAR(60) NOT NULL,
        nome NVARCHAR(80) NOT NULL,
        tipo NVARCHAR(12) NOT NULL CONSTRAINT DF_chat_canais_tipo DEFAULT 'conversa',
        quem_envia NVARCHAR(400) NULL,
        ativo BIT NOT NULL CONSTRAINT DF_chat_canais_ativo DEFAULT 1,
        criado_por NVARCHAR(180) NULL,
        criado_em DATETIME2(0) NOT NULL CONSTRAINT DF_chat_canais_criado_em DEFAULT SYSUTCDATETIME(),
        CONSTRAINT UQ_chat_canais UNIQUE (unidade, nome),
        CONSTRAINT CK_chat_canais_tipo CHECK (tipo IN ('conversa', 'comunicados'))
    );
END;

IF OBJECT_ID('dbo.chat_mensagens', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.chat_mensagens (
        id_mensagem BIGINT IDENTITY(1,1) NOT NULL CONSTRAINT PK_chat_mensagens PRIMARY KEY,
        id_canal INT NOT NULL CONSTRAINT FK_chat_mensagens_canal REFERENCES dbo.chat_canais(id_canal),
        autor_id INT NULL,
        autor_login NVARCHAR(180) NOT NULL,
        autor_nome NVARCHAR(180) NOT NULL,
        autor_cargo NVARCHAR(120) NULL,
        texto NVARCHAR(4000) NOT NULL,
        responde_a BIGINT NULL CONSTRAINT FK_chat_mensagens_responde REFERENCES dbo.chat_mensagens(id_mensagem),
        criado_em DATETIME2(3) NOT NULL CONSTRAINT DF_chat_mensagens_criado_em DEFAULT SYSUTCDATETIME(),
        editado_em DATETIME2(3) NULL,
        apagado_em DATETIME2(3) NULL
    );
END;

IF OBJECT_ID('dbo.chat_leitura', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.chat_leitura (
        usuario NVARCHAR(180) NOT NULL,
        id_canal INT NOT NULL CONSTRAINT FK_chat_leitura_canal REFERENCES dbo.chat_canais(id_canal),
        ultima_mensagem_lida BIGINT NOT NULL CONSTRAINT DF_chat_leitura_ultima DEFAULT 0,
        atualizado_em DATETIME2(0) NOT NULL CONSTRAINT DF_chat_leitura_atualizado_em DEFAULT SYSUTCDATETIME(),
        CONSTRAINT PK_chat_leitura PRIMARY KEY (usuario, id_canal)
    );
END;

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_chat_mensagens_canal_id' AND object_id = OBJECT_ID('dbo.chat_mensagens'))
BEGIN
    CREATE INDEX IX_chat_mensagens_canal_id ON dbo.chat_mensagens(id_canal, id_mensagem);
END;

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_chat_canais_unidade' AND object_id = OBJECT_ID('dbo.chat_canais'))
BEGIN
    CREATE INDEX IX_chat_canais_unidade ON dbo.chat_canais(unidade, ativo);
END;

IF OBJECT_ID('dbo.operacoes', 'U') IS NOT NULL
    INSERT INTO dbo.chat_canais (unidade, nome, tipo, quem_envia, ativo, criado_por) SELECT o.chave, N'Geral', 'conversa', NULL, 1, N'V072' FROM dbo.operacoes o WHERE o.ativo = 1 AND o.chave IS NOT NULL AND LTRIM(RTRIM(o.chave)) <> N'' AND NOT EXISTS (SELECT 1 FROM dbo.chat_canais c WHERE c.unidade = o.chave AND c.nome = N'Geral');

IF OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL
BEGIN
    IF NOT EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = 'chat.usar')
        INSERT INTO dbo.permissoes (chave, modulo, descricao, critica, criado_em)
        VALUES ('chat.usar', N'Chat', N'Usar o Chat: ler e escrever nos canais das Unidades a que a pessoa est' + NCHAR(225) + N' vinculada.', 0, GETDATE());
END;

IF COL_LENGTH('dbo.permissoes', 'modulo_dono') IS NOT NULL
    EXEC(N'UPDATE dbo.permissoes SET modulo_dono = ''operacao'', abre_modulo = 0 WHERE chave = ''chat.usar'' AND modulo_dono IS NULL;');

IF OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL
BEGIN
    IF NOT EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = 'chat.administrar')
        INSERT INTO dbo.permissoes (chave, modulo, descricao, critica, criado_em)
        VALUES ('chat.administrar', N'Chat', N'Administrar os canais do Chat (criar, renomear, desativar e definir quem envia).', 1, GETDATE());
END;

IF COL_LENGTH('dbo.permissoes', 'modulo_dono') IS NOT NULL
    EXEC(N'UPDATE dbo.permissoes SET modulo_dono = ''operacao'', abre_modulo = 0 WHERE chave = ''chat.administrar'' AND modulo_dono IS NULL;');

IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL AND OBJECT_ID('dbo.perfis', 'U') IS NOT NULL AND OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL
BEGIN
    IF EXISTS (SELECT 1 FROM dbo.perfis WHERE id_perfil = 'administrador')
       AND EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = 'chat.administrar')
       AND NOT EXISTS (SELECT 1 FROM dbo.perfil_permissoes WHERE id_perfil = 'administrador' AND chave_permissao = 'chat.administrar')
        INSERT INTO dbo.perfil_permissoes (id_perfil, chave_permissao, permitido, criado_em, atualizado_em)
        VALUES ('administrador', 'chat.administrar', 1, GETDATE(), GETDATE());
END;

IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL AND OBJECT_ID('dbo.perfis', 'U') IS NOT NULL AND OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL
BEGIN
    IF EXISTS (SELECT 1 FROM dbo.perfis WHERE id_perfil = 'administrador')
       AND EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = 'chat.usar')
       AND NOT EXISTS (SELECT 1 FROM dbo.perfil_permissoes WHERE id_perfil = 'administrador' AND chave_permissao = 'chat.usar')
        INSERT INTO dbo.perfil_permissoes (id_perfil, chave_permissao, permitido, criado_em, atualizado_em)
        VALUES ('administrador', 'chat.usar', 1, GETDATE(), GETDATE());
END;

IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL AND OBJECT_ID('dbo.perfis', 'U') IS NOT NULL AND OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL
BEGIN
    IF EXISTS (SELECT 1 FROM dbo.perfis WHERE id_perfil = 'analista_ti')
       AND EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = 'chat.usar')
       AND NOT EXISTS (SELECT 1 FROM dbo.perfil_permissoes WHERE id_perfil = 'analista_ti' AND chave_permissao = 'chat.usar')
        INSERT INTO dbo.perfil_permissoes (id_perfil, chave_permissao, permitido, criado_em, atualizado_em)
        VALUES ('analista_ti', 'chat.usar', 1, GETDATE(), GETDATE());
END;

IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL AND OBJECT_ID('dbo.perfis', 'U') IS NOT NULL AND OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL
BEGIN
    IF EXISTS (SELECT 1 FROM dbo.perfis WHERE id_perfil = 'control_desk')
       AND EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = 'chat.usar')
       AND NOT EXISTS (SELECT 1 FROM dbo.perfil_permissoes WHERE id_perfil = 'control_desk' AND chave_permissao = 'chat.usar')
        INSERT INTO dbo.perfil_permissoes (id_perfil, chave_permissao, permitido, criado_em, atualizado_em)
        VALUES ('control_desk', 'chat.usar', 1, GETDATE(), GETDATE());
END;

IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL AND OBJECT_ID('dbo.perfis', 'U') IS NOT NULL AND OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL
BEGIN
    IF EXISTS (SELECT 1 FROM dbo.perfis WHERE id_perfil = 'dp')
       AND EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = 'chat.usar')
       AND NOT EXISTS (SELECT 1 FROM dbo.perfil_permissoes WHERE id_perfil = 'dp' AND chave_permissao = 'chat.usar')
        INSERT INTO dbo.perfil_permissoes (id_perfil, chave_permissao, permitido, criado_em, atualizado_em)
        VALUES ('dp', 'chat.usar', 1, GETDATE(), GETDATE());
END;

IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL AND OBJECT_ID('dbo.perfis', 'U') IS NOT NULL AND OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL
BEGIN
    IF EXISTS (SELECT 1 FROM dbo.perfis WHERE id_perfil = 'estagiario')
       AND EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = 'chat.usar')
       AND NOT EXISTS (SELECT 1 FROM dbo.perfil_permissoes WHERE id_perfil = 'estagiario' AND chave_permissao = 'chat.usar')
        INSERT INTO dbo.perfil_permissoes (id_perfil, chave_permissao, permitido, criado_em, atualizado_em)
        VALUES ('estagiario', 'chat.usar', 1, GETDATE(), GETDATE());
END;

IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL AND OBJECT_ID('dbo.perfis', 'U') IS NOT NULL AND OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL
BEGIN
    IF EXISTS (SELECT 1 FROM dbo.perfis WHERE id_perfil = 'funcionario')
       AND EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = 'chat.usar')
       AND NOT EXISTS (SELECT 1 FROM dbo.perfil_permissoes WHERE id_perfil = 'funcionario' AND chave_permissao = 'chat.usar')
        INSERT INTO dbo.perfil_permissoes (id_perfil, chave_permissao, permitido, criado_em, atualizado_em)
        VALUES ('funcionario', 'chat.usar', 1, GETDATE(), GETDATE());
END;

IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL AND OBJECT_ID('dbo.perfis', 'U') IS NOT NULL AND OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL
BEGIN
    IF EXISTS (SELECT 1 FROM dbo.perfis WHERE id_perfil = 'gestor')
       AND EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = 'chat.usar')
       AND NOT EXISTS (SELECT 1 FROM dbo.perfil_permissoes WHERE id_perfil = 'gestor' AND chave_permissao = 'chat.usar')
        INSERT INTO dbo.perfil_permissoes (id_perfil, chave_permissao, permitido, criado_em, atualizado_em)
        VALUES ('gestor', 'chat.usar', 1, GETDATE(), GETDATE());
END;

IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL AND OBJECT_ID('dbo.perfis', 'U') IS NOT NULL AND OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL
BEGIN
    IF EXISTS (SELECT 1 FROM dbo.perfis WHERE id_perfil = 'operador')
       AND EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = 'chat.usar')
       AND NOT EXISTS (SELECT 1 FROM dbo.perfil_permissoes WHERE id_perfil = 'operador' AND chave_permissao = 'chat.usar')
        INSERT INTO dbo.perfil_permissoes (id_perfil, chave_permissao, permitido, criado_em, atualizado_em)
        VALUES ('operador', 'chat.usar', 1, GETDATE(), GETDATE());
END;

IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL AND OBJECT_ID('dbo.perfis', 'U') IS NOT NULL AND OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL
BEGIN
    IF EXISTS (SELECT 1 FROM dbo.perfis WHERE id_perfil = 'qualidade')
       AND EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = 'chat.usar')
       AND NOT EXISTS (SELECT 1 FROM dbo.perfil_permissoes WHERE id_perfil = 'qualidade' AND chave_permissao = 'chat.usar')
        INSERT INTO dbo.perfil_permissoes (id_perfil, chave_permissao, permitido, criado_em, atualizado_em)
        VALUES ('qualidade', 'chat.usar', 1, GETDATE(), GETDATE());
END;

IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL AND OBJECT_ID('dbo.perfis', 'U') IS NOT NULL AND OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL
BEGIN
    IF EXISTS (SELECT 1 FROM dbo.perfis WHERE id_perfil = 'rh')
       AND EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = 'chat.usar')
       AND NOT EXISTS (SELECT 1 FROM dbo.perfil_permissoes WHERE id_perfil = 'rh' AND chave_permissao = 'chat.usar')
        INSERT INTO dbo.perfil_permissoes (id_perfil, chave_permissao, permitido, criado_em, atualizado_em)
        VALUES ('rh', 'chat.usar', 1, GETDATE(), GETDATE());
END;

IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL AND OBJECT_ID('dbo.perfis', 'U') IS NOT NULL AND OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL
BEGIN
    IF EXISTS (SELECT 1 FROM dbo.perfis WHERE id_perfil = 'supervisor')
       AND EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = 'chat.usar')
       AND NOT EXISTS (SELECT 1 FROM dbo.perfil_permissoes WHERE id_perfil = 'supervisor' AND chave_permissao = 'chat.usar')
        INSERT INTO dbo.perfil_permissoes (id_perfil, chave_permissao, permitido, criado_em, atualizado_em)
        VALUES ('supervisor', 'chat.usar', 1, GETDATE(), GETDATE());
END;

IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL AND OBJECT_ID('dbo.perfis', 'U') IS NOT NULL AND OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL
BEGIN
    IF EXISTS (SELECT 1 FROM dbo.perfis WHERE id_perfil = 'tecnico_junior')
       AND EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = 'chat.usar')
       AND NOT EXISTS (SELECT 1 FROM dbo.perfil_permissoes WHERE id_perfil = 'tecnico_junior' AND chave_permissao = 'chat.usar')
        INSERT INTO dbo.perfil_permissoes (id_perfil, chave_permissao, permitido, criado_em, atualizado_em)
        VALUES ('tecnico_junior', 'chat.usar', 1, GETDATE(), GETDATE());
END;

IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL AND OBJECT_ID('dbo.perfis', 'U') IS NOT NULL AND OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL
BEGIN
    IF EXISTS (SELECT 1 FROM dbo.perfis WHERE id_perfil = 'tecnico_pleno')
       AND EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = 'chat.usar')
       AND NOT EXISTS (SELECT 1 FROM dbo.perfil_permissoes WHERE id_perfil = 'tecnico_pleno' AND chave_permissao = 'chat.usar')
        INSERT INTO dbo.perfil_permissoes (id_perfil, chave_permissao, permitido, criado_em, atualizado_em)
        VALUES ('tecnico_pleno', 'chat.usar', 1, GETDATE(), GETDATE());
END;

IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL AND OBJECT_ID('dbo.perfis', 'U') IS NOT NULL AND OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL
BEGIN
    IF EXISTS (SELECT 1 FROM dbo.perfis WHERE id_perfil = 'tecnico_senior')
       AND EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = 'chat.usar')
       AND NOT EXISTS (SELECT 1 FROM dbo.perfil_permissoes WHERE id_perfil = 'tecnico_senior' AND chave_permissao = 'chat.usar')
        INSERT INTO dbo.perfil_permissoes (id_perfil, chave_permissao, permitido, criado_em, atualizado_em)
        VALUES ('tecnico_senior', 'chat.usar', 1, GETDATE(), GETDATE());
END;

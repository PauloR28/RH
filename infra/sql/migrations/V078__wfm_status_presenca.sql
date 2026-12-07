-- Conecta - WFM V078: status de presenca personalizados por operacao e permissao para cadastra-los.
-- Aditiva e idempotente. Gerada de rh_api/repositories/wfm_schema_v078.py (um teste garante que coincide com o bootstrap).
-- Nao altera dbo.wfm_presencas: os lancamentos ja feitos continuam como estao.

IF OBJECT_ID('dbo.wfm_presenca_status', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.wfm_presenca_status (
        id_status INT IDENTITY(1,1) NOT NULL PRIMARY KEY,
        operacao NVARCHAR(60) NOT NULL,
        codigo NVARCHAR(20) NOT NULL,
        sigla NVARCHAR(4) NOT NULL,
        rotulo NVARCHAR(60) NOT NULL,
        categoria NVARCHAR(20) NOT NULL,
        ativo BIT NOT NULL CONSTRAINT DF_wfm_presenca_status_ativo DEFAULT 1,
        criado_por NVARCHAR(180) NULL,
        criado_em DATETIME NOT NULL CONSTRAINT DF_wfm_presenca_status_criado_em DEFAULT GETDATE(),
        atualizado_em DATETIME NOT NULL CONSTRAINT DF_wfm_presenca_status_atualizado_em DEFAULT GETDATE(),
        CONSTRAINT UQ_wfm_presenca_status UNIQUE (operacao, codigo)
    );
END;

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_wfm_presenca_status_sigla' AND object_id = OBJECT_ID('dbo.wfm_presenca_status'))
BEGIN
    CREATE INDEX IX_wfm_presenca_status_sigla ON dbo.wfm_presenca_status(operacao, sigla);
END;

IF OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL
BEGIN
    IF NOT EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = 'wfm.presenca_status.editar')
        INSERT INTO dbo.permissoes (chave, modulo, descricao, critica, criado_em)
        VALUES ('wfm.presenca_status.editar', N'WFM', N'Criar, editar, desativar e excluir os status de presen' + NCHAR(231) + N'a personalizados da opera' + NCHAR(231) + NCHAR(227) + N'o (siglas da Presen' + NCHAR(231) + N'a).', 1, GETDATE());
END;

IF COL_LENGTH('dbo.permissoes', 'modulo_dono') IS NOT NULL
    EXEC(N'UPDATE dbo.permissoes SET modulo_dono = ''operacao'', abre_modulo = 0 WHERE chave = ''wfm.presenca_status.editar'' AND modulo_dono IS NULL;');

IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL AND OBJECT_ID('dbo.perfis', 'U') IS NOT NULL AND OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL
BEGIN
    IF EXISTS (SELECT 1 FROM dbo.perfis WHERE id_perfil = 'administrador')
       AND EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = 'wfm.presenca_status.editar')
       AND NOT EXISTS (SELECT 1 FROM dbo.perfil_permissoes WHERE id_perfil = 'administrador' AND chave_permissao = 'wfm.presenca_status.editar')
        INSERT INTO dbo.perfil_permissoes (id_perfil, chave_permissao, permitido, criado_em, atualizado_em)
        VALUES ('administrador', 'wfm.presenca_status.editar', 1, GETDATE(), GETDATE());
END;

IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL AND OBJECT_ID('dbo.perfis', 'U') IS NOT NULL AND OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL
BEGIN
    IF EXISTS (SELECT 1 FROM dbo.perfis WHERE id_perfil = 'supervisor')
       AND EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = 'wfm.presenca_status.editar')
       AND NOT EXISTS (SELECT 1 FROM dbo.perfil_permissoes WHERE id_perfil = 'supervisor' AND chave_permissao = 'wfm.presenca_status.editar')
        INSERT INTO dbo.perfil_permissoes (id_perfil, chave_permissao, permitido, criado_em, atualizado_em)
        VALUES ('supervisor', 'wfm.presenca_status.editar', 1, GETDATE(), GETDATE());
END;

IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL AND OBJECT_ID('dbo.perfis', 'U') IS NOT NULL AND OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL
BEGIN
    IF EXISTS (SELECT 1 FROM dbo.perfis WHERE id_perfil = 'control_desk')
       AND EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = 'wfm.presenca_status.editar')
       AND NOT EXISTS (SELECT 1 FROM dbo.perfil_permissoes WHERE id_perfil = 'control_desk' AND chave_permissao = 'wfm.presenca_status.editar')
        INSERT INTO dbo.perfil_permissoes (id_perfil, chave_permissao, permitido, criado_em, atualizado_em)
        VALUES ('control_desk', 'wfm.presenca_status.editar', 1, GETDATE(), GETDATE());
END;

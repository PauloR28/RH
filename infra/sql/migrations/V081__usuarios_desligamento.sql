-- Conecta - V081: desligamento (Turnover) irreversivel do operador (dbo.usuarios_desligamento) e permissao wfm.turnover.registrar.
-- Aditiva e idempotente. Gerada de rh_api/repositories/usuarios_desligamento.py (um teste garante que coincide).
-- Nao altera dados existentes.

IF OBJECT_ID('dbo.usuarios_desligamento', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.usuarios_desligamento (
        id INT IDENTITY(1,1) NOT NULL PRIMARY KEY,
        id_usuario INT NOT NULL,
        operacao_base NVARCHAR(60) NOT NULL,
        data_desligamento DATE NOT NULL,
        registrado_por NVARCHAR(180) NOT NULL,
        registrado_em DATETIME NOT NULL CONSTRAINT DF_usuarios_desligamento_registrado_em DEFAULT GETDATE(),
        confirmado_por NVARCHAR(180) NOT NULL,
        motivo NVARCHAR(300) NULL,
        aplicado_em DATETIME NULL,
        CONSTRAINT UQ_usuarios_desligamento_usuario UNIQUE (id_usuario)
    );
END;

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_usuarios_desligamento_operacao' AND object_id = OBJECT_ID('dbo.usuarios_desligamento'))
BEGIN
    CREATE INDEX IX_usuarios_desligamento_operacao ON dbo.usuarios_desligamento(operacao_base, data_desligamento);
END;

IF OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL
BEGIN
    IF NOT EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = 'wfm.turnover.registrar')
        INSERT INTO dbo.permissoes (chave, modulo, descricao, critica, criado_em)
        VALUES ('wfm.turnover.registrar', N'WFM', N'Registrar o Turnover (desligamento irrevers' + NCHAR(237) + N'vel) de um operador na data informada: desativa o perfil e mant' + NCHAR(233) + N'm o hist' + NCHAR(243) + N'rico.', 1, GETDATE());
END;

IF COL_LENGTH('dbo.permissoes', 'modulo_dono') IS NOT NULL
    EXEC(N'UPDATE dbo.permissoes SET modulo_dono = ''operacao'', abre_modulo = 0 WHERE chave = ''wfm.turnover.registrar'' AND modulo_dono IS NULL;');

IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL AND OBJECT_ID('dbo.perfis', 'U') IS NOT NULL AND OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL
BEGIN
    IF EXISTS (SELECT 1 FROM dbo.perfis WHERE id_perfil = 'administrador')
       AND EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = 'wfm.turnover.registrar')
       AND NOT EXISTS (SELECT 1 FROM dbo.perfil_permissoes WHERE id_perfil = 'administrador' AND chave_permissao = 'wfm.turnover.registrar')
        INSERT INTO dbo.perfil_permissoes (id_perfil, chave_permissao, permitido, criado_em, atualizado_em)
        VALUES ('administrador', 'wfm.turnover.registrar', 1, GETDATE(), GETDATE());
END;

IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL AND OBJECT_ID('dbo.perfis', 'U') IS NOT NULL AND OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL
BEGIN
    IF EXISTS (SELECT 1 FROM dbo.perfis WHERE id_perfil = 'supervisor')
       AND EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = 'wfm.turnover.registrar')
       AND NOT EXISTS (SELECT 1 FROM dbo.perfil_permissoes WHERE id_perfil = 'supervisor' AND chave_permissao = 'wfm.turnover.registrar')
        INSERT INTO dbo.perfil_permissoes (id_perfil, chave_permissao, permitido, criado_em, atualizado_em)
        VALUES ('supervisor', 'wfm.turnover.registrar', 1, GETDATE(), GETDATE());
END;

IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL AND OBJECT_ID('dbo.perfis', 'U') IS NOT NULL AND OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL
BEGIN
    IF EXISTS (SELECT 1 FROM dbo.perfis WHERE id_perfil = 'gestor')
       AND EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = 'wfm.turnover.registrar')
       AND NOT EXISTS (SELECT 1 FROM dbo.perfil_permissoes WHERE id_perfil = 'gestor' AND chave_permissao = 'wfm.turnover.registrar')
        INSERT INTO dbo.perfil_permissoes (id_perfil, chave_permissao, permitido, criado_em, atualizado_em)
        VALUES ('gestor', 'wfm.turnover.registrar', 1, GETDATE(), GETDATE());
END;

-- Conecta - Chat: moderacao (V094). Aditiva e idempotente: nao altera nem remove dados existentes.
-- Gerada de rh_api/repositories/chat_moderacao_schema.py (um teste garante que coincide com o bootstrap runtime).
-- Colunas chat_canais.fechado_em/fechado_por e chat_mensagens.apagado_por; permissoes chat.exportar e chat.moderar.

IF OBJECT_ID('dbo.chat_canais', 'U') IS NOT NULL AND COL_LENGTH('dbo.chat_canais', 'fechado_em') IS NULL
BEGIN
    ALTER TABLE dbo.chat_canais ADD fechado_em DATETIME2(0) NULL;
END;

IF OBJECT_ID('dbo.chat_canais', 'U') IS NOT NULL AND COL_LENGTH('dbo.chat_canais', 'fechado_por') IS NULL
BEGIN
    ALTER TABLE dbo.chat_canais ADD fechado_por NVARCHAR(180) NULL;
END;

IF OBJECT_ID('dbo.chat_mensagens', 'U') IS NOT NULL AND COL_LENGTH('dbo.chat_mensagens', 'apagado_por') IS NULL
BEGIN
    ALTER TABLE dbo.chat_mensagens ADD apagado_por NVARCHAR(180) NULL;
END;

IF OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL
BEGIN
    IF NOT EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = 'chat.exportar')
        INSERT INTO dbo.permissoes (chave, modulo, descricao, critica, criado_em)
        VALUES ('chat.exportar', N'Chat', N'Exportar conversas do Chat (CSV ou TXT), com registro na Auditoria.', 1, GETDATE());
END;

IF COL_LENGTH('dbo.permissoes', 'modulo_dono') IS NOT NULL
    EXEC(N'UPDATE dbo.permissoes SET modulo_dono = ''core'', abre_modulo = 0 WHERE chave = ''chat.exportar'' AND modulo_dono IS NULL;');

IF OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL
BEGIN
    IF NOT EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = 'chat.moderar')
        INSERT INTO dbo.permissoes (chave, modulo, descricao, critica, criado_em)
        VALUES ('chat.moderar', N'Chat', N'Ver conversas do Chat, editar e excluir mensagens e fechar canais.', 1, GETDATE());
END;

IF COL_LENGTH('dbo.permissoes', 'modulo_dono') IS NOT NULL
    EXEC(N'UPDATE dbo.permissoes SET modulo_dono = ''core'', abre_modulo = 0 WHERE chave = ''chat.moderar'' AND modulo_dono IS NULL;');

IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL AND OBJECT_ID('dbo.perfis', 'U') IS NOT NULL AND OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL
BEGIN
    IF EXISTS (SELECT 1 FROM dbo.perfis WHERE id_perfil = 'administrador')
       AND EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = 'chat.exportar')
       AND NOT EXISTS (SELECT 1 FROM dbo.perfil_permissoes WHERE id_perfil = 'administrador' AND chave_permissao = 'chat.exportar')
        INSERT INTO dbo.perfil_permissoes (id_perfil, chave_permissao, permitido, criado_em, atualizado_em)
        VALUES ('administrador', 'chat.exportar', 1, GETDATE(), GETDATE());
END;

IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL AND OBJECT_ID('dbo.perfis', 'U') IS NOT NULL AND OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL
BEGIN
    IF EXISTS (SELECT 1 FROM dbo.perfis WHERE id_perfil = 'administrador')
       AND EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = 'chat.moderar')
       AND NOT EXISTS (SELECT 1 FROM dbo.perfil_permissoes WHERE id_perfil = 'administrador' AND chave_permissao = 'chat.moderar')
        INSERT INTO dbo.perfil_permissoes (id_perfil, chave_permissao, permitido, criado_em, atualizado_em)
        VALUES ('administrador', 'chat.moderar', 1, GETDATE(), GETDATE());
END;

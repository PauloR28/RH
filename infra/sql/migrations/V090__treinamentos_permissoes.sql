-- Conecta - Treinamentos: permissoes proprias (V090). Aditiva e idempotente: nao altera nem remove dados existentes.
-- Gerada de rh_api/repositories/treinamentos_permissoes_schema.py (um teste garante que coincidem).

IF OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL
BEGIN
    IF NOT EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = 'treinamentos.visualizar')
        INSERT INTO dbo.permissoes (chave, modulo, descricao, critica, criado_em)
        VALUES ('treinamentos.visualizar', N'Treinamentos', N'Ver os treinamentos da opera' + NCHAR(231) + NCHAR(227) + N'o e quem participa deles.', 0, GETDATE());
END;

IF COL_LENGTH('dbo.permissoes', 'modulo_dono') IS NOT NULL
    EXEC(N'UPDATE dbo.permissoes SET modulo_dono = ''core'', abre_modulo = 0 WHERE chave = ''treinamentos.visualizar'' AND modulo_dono IS NULL;');

IF OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL
BEGIN
    IF NOT EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = 'treinamentos.criar')
        INSERT INTO dbo.permissoes (chave, modulo, descricao, critica, criado_em)
        VALUES ('treinamentos.criar', N'Treinamentos', N'Criar treinamentos.', 1, GETDATE());
END;

IF COL_LENGTH('dbo.permissoes', 'modulo_dono') IS NOT NULL
    EXEC(N'UPDATE dbo.permissoes SET modulo_dono = ''core'', abre_modulo = 0 WHERE chave = ''treinamentos.criar'' AND modulo_dono IS NULL;');

IF OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL
BEGIN
    IF NOT EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = 'treinamentos.editar')
        INSERT INTO dbo.permissoes (chave, modulo, descricao, critica, criado_em)
        VALUES ('treinamentos.editar', N'Treinamentos', N'Editar treinamentos e atribuir, reagendar ou encerrar participantes.', 1, GETDATE());
END;

IF COL_LENGTH('dbo.permissoes', 'modulo_dono') IS NOT NULL
    EXEC(N'UPDATE dbo.permissoes SET modulo_dono = ''core'', abre_modulo = 0 WHERE chave = ''treinamentos.editar'' AND modulo_dono IS NULL;');

IF OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL
BEGIN
    IF NOT EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = 'treinamentos.presenca')
        INSERT INTO dbo.permissoes (chave, modulo, descricao, critica, criado_em)
        VALUES ('treinamentos.presenca', N'Treinamentos', N'Lan' + NCHAR(231) + N'ar a presen' + NCHAR(231) + N'a nos treinamentos.', 1, GETDATE());
END;

IF COL_LENGTH('dbo.permissoes', 'modulo_dono') IS NOT NULL
    EXEC(N'UPDATE dbo.permissoes SET modulo_dono = ''core'', abre_modulo = 0 WHERE chave = ''treinamentos.presenca'' AND modulo_dono IS NULL;');

IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL AND OBJECT_ID('dbo.perfis', 'U') IS NOT NULL AND OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL
BEGIN
    IF EXISTS (SELECT 1 FROM dbo.perfis WHERE id_perfil = 'administrador')
       AND EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = 'treinamentos.visualizar')
       AND NOT EXISTS (SELECT 1 FROM dbo.perfil_permissoes WHERE id_perfil = 'administrador' AND chave_permissao = 'treinamentos.visualizar')
        INSERT INTO dbo.perfil_permissoes (id_perfil, chave_permissao, permitido, criado_em, atualizado_em)
        VALUES ('administrador', 'treinamentos.visualizar', 1, GETDATE(), GETDATE());
END;

IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL AND OBJECT_ID('dbo.perfis', 'U') IS NOT NULL AND OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL
BEGIN
    IF EXISTS (SELECT 1 FROM dbo.perfis WHERE id_perfil = 'administrador')
       AND EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = 'treinamentos.criar')
       AND NOT EXISTS (SELECT 1 FROM dbo.perfil_permissoes WHERE id_perfil = 'administrador' AND chave_permissao = 'treinamentos.criar')
        INSERT INTO dbo.perfil_permissoes (id_perfil, chave_permissao, permitido, criado_em, atualizado_em)
        VALUES ('administrador', 'treinamentos.criar', 1, GETDATE(), GETDATE());
END;

IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL AND OBJECT_ID('dbo.perfis', 'U') IS NOT NULL AND OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL
BEGIN
    IF EXISTS (SELECT 1 FROM dbo.perfis WHERE id_perfil = 'administrador')
       AND EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = 'treinamentos.editar')
       AND NOT EXISTS (SELECT 1 FROM dbo.perfil_permissoes WHERE id_perfil = 'administrador' AND chave_permissao = 'treinamentos.editar')
        INSERT INTO dbo.perfil_permissoes (id_perfil, chave_permissao, permitido, criado_em, atualizado_em)
        VALUES ('administrador', 'treinamentos.editar', 1, GETDATE(), GETDATE());
END;

IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL AND OBJECT_ID('dbo.perfis', 'U') IS NOT NULL AND OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL
BEGIN
    IF EXISTS (SELECT 1 FROM dbo.perfis WHERE id_perfil = 'administrador')
       AND EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = 'treinamentos.presenca')
       AND NOT EXISTS (SELECT 1 FROM dbo.perfil_permissoes WHERE id_perfil = 'administrador' AND chave_permissao = 'treinamentos.presenca')
        INSERT INTO dbo.perfil_permissoes (id_perfil, chave_permissao, permitido, criado_em, atualizado_em)
        VALUES ('administrador', 'treinamentos.presenca', 1, GETDATE(), GETDATE());
END;

IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL AND OBJECT_ID('dbo.perfis', 'U') IS NOT NULL AND OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL
BEGIN
    IF EXISTS (SELECT 1 FROM dbo.perfis WHERE id_perfil = 'supervisor')
       AND EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = 'treinamentos.visualizar')
       AND NOT EXISTS (SELECT 1 FROM dbo.perfil_permissoes WHERE id_perfil = 'supervisor' AND chave_permissao = 'treinamentos.visualizar')
        INSERT INTO dbo.perfil_permissoes (id_perfil, chave_permissao, permitido, criado_em, atualizado_em)
        VALUES ('supervisor', 'treinamentos.visualizar', 1, GETDATE(), GETDATE());
END;

IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL AND OBJECT_ID('dbo.perfis', 'U') IS NOT NULL AND OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL
BEGIN
    IF EXISTS (SELECT 1 FROM dbo.perfis WHERE id_perfil = 'supervisor')
       AND EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = 'treinamentos.criar')
       AND NOT EXISTS (SELECT 1 FROM dbo.perfil_permissoes WHERE id_perfil = 'supervisor' AND chave_permissao = 'treinamentos.criar')
        INSERT INTO dbo.perfil_permissoes (id_perfil, chave_permissao, permitido, criado_em, atualizado_em)
        VALUES ('supervisor', 'treinamentos.criar', 1, GETDATE(), GETDATE());
END;

IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL AND OBJECT_ID('dbo.perfis', 'U') IS NOT NULL AND OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL
BEGIN
    IF EXISTS (SELECT 1 FROM dbo.perfis WHERE id_perfil = 'supervisor')
       AND EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = 'treinamentos.editar')
       AND NOT EXISTS (SELECT 1 FROM dbo.perfil_permissoes WHERE id_perfil = 'supervisor' AND chave_permissao = 'treinamentos.editar')
        INSERT INTO dbo.perfil_permissoes (id_perfil, chave_permissao, permitido, criado_em, atualizado_em)
        VALUES ('supervisor', 'treinamentos.editar', 1, GETDATE(), GETDATE());
END;

IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL AND OBJECT_ID('dbo.perfis', 'U') IS NOT NULL AND OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL
BEGIN
    IF EXISTS (SELECT 1 FROM dbo.perfis WHERE id_perfil = 'supervisor')
       AND EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = 'treinamentos.presenca')
       AND NOT EXISTS (SELECT 1 FROM dbo.perfil_permissoes WHERE id_perfil = 'supervisor' AND chave_permissao = 'treinamentos.presenca')
        INSERT INTO dbo.perfil_permissoes (id_perfil, chave_permissao, permitido, criado_em, atualizado_em)
        VALUES ('supervisor', 'treinamentos.presenca', 1, GETDATE(), GETDATE());
END;

IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL AND OBJECT_ID('dbo.perfis', 'U') IS NOT NULL AND OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL
BEGIN
    IF EXISTS (SELECT 1 FROM dbo.perfis WHERE id_perfil = 'qualidade')
       AND EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = 'treinamentos.visualizar')
       AND NOT EXISTS (SELECT 1 FROM dbo.perfil_permissoes WHERE id_perfil = 'qualidade' AND chave_permissao = 'treinamentos.visualizar')
        INSERT INTO dbo.perfil_permissoes (id_perfil, chave_permissao, permitido, criado_em, atualizado_em)
        VALUES ('qualidade', 'treinamentos.visualizar', 1, GETDATE(), GETDATE());
END;

IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL AND OBJECT_ID('dbo.perfis', 'U') IS NOT NULL AND OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL
BEGIN
    IF EXISTS (SELECT 1 FROM dbo.perfis WHERE id_perfil = 'qualidade')
       AND EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = 'treinamentos.criar')
       AND NOT EXISTS (SELECT 1 FROM dbo.perfil_permissoes WHERE id_perfil = 'qualidade' AND chave_permissao = 'treinamentos.criar')
        INSERT INTO dbo.perfil_permissoes (id_perfil, chave_permissao, permitido, criado_em, atualizado_em)
        VALUES ('qualidade', 'treinamentos.criar', 1, GETDATE(), GETDATE());
END;

IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL AND OBJECT_ID('dbo.perfis', 'U') IS NOT NULL AND OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL
BEGIN
    IF EXISTS (SELECT 1 FROM dbo.perfis WHERE id_perfil = 'qualidade')
       AND EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = 'treinamentos.editar')
       AND NOT EXISTS (SELECT 1 FROM dbo.perfil_permissoes WHERE id_perfil = 'qualidade' AND chave_permissao = 'treinamentos.editar')
        INSERT INTO dbo.perfil_permissoes (id_perfil, chave_permissao, permitido, criado_em, atualizado_em)
        VALUES ('qualidade', 'treinamentos.editar', 1, GETDATE(), GETDATE());
END;

IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL AND OBJECT_ID('dbo.perfis', 'U') IS NOT NULL AND OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL
BEGIN
    IF EXISTS (SELECT 1 FROM dbo.perfis WHERE id_perfil = 'qualidade')
       AND EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = 'treinamentos.presenca')
       AND NOT EXISTS (SELECT 1 FROM dbo.perfil_permissoes WHERE id_perfil = 'qualidade' AND chave_permissao = 'treinamentos.presenca')
        INSERT INTO dbo.perfil_permissoes (id_perfil, chave_permissao, permitido, criado_em, atualizado_em)
        VALUES ('qualidade', 'treinamentos.presenca', 1, GETDATE(), GETDATE());
END;

IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL AND OBJECT_ID('dbo.perfis', 'U') IS NOT NULL AND OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL
BEGIN
    IF EXISTS (SELECT 1 FROM dbo.perfis WHERE id_perfil = 'qualidade')
       AND EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = 'onboarding.visualizar')
       AND NOT EXISTS (SELECT 1 FROM dbo.perfil_permissoes WHERE id_perfil = 'qualidade' AND chave_permissao = 'onboarding.visualizar')
        INSERT INTO dbo.perfil_permissoes (id_perfil, chave_permissao, permitido, criado_em, atualizado_em)
        VALUES ('qualidade', 'onboarding.visualizar', 1, GETDATE(), GETDATE());
END;

IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL AND OBJECT_ID('dbo.perfis', 'U') IS NOT NULL AND OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL
BEGIN
    IF EXISTS (SELECT 1 FROM dbo.perfis WHERE id_perfil = 'qualidade')
       AND EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = 'onboarding.concluir_proprio')
       AND NOT EXISTS (SELECT 1 FROM dbo.perfil_permissoes WHERE id_perfil = 'qualidade' AND chave_permissao = 'onboarding.concluir_proprio')
        INSERT INTO dbo.perfil_permissoes (id_perfil, chave_permissao, permitido, criado_em, atualizado_em)
        VALUES ('qualidade', 'onboarding.concluir_proprio', 1, GETDATE(), GETDATE());
END;

IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL AND OBJECT_ID('dbo.perfis', 'U') IS NOT NULL AND OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL
BEGIN
    IF EXISTS (SELECT 1 FROM dbo.perfis WHERE id_perfil = 'qualidade')
       AND EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = 'sessao.treinamentos.acessar')
       AND NOT EXISTS (SELECT 1 FROM dbo.perfil_permissoes WHERE id_perfil = 'qualidade' AND chave_permissao = 'sessao.treinamentos.acessar')
        INSERT INTO dbo.perfil_permissoes (id_perfil, chave_permissao, permitido, criado_em, atualizado_em)
        VALUES ('qualidade', 'sessao.treinamentos.acessar', 1, GETDATE(), GETDATE());
END;

IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL
    INSERT INTO dbo.perfil_permissoes (id_perfil, chave_permissao, permitido, criado_em, atualizado_em)
    SELECT pp.id_perfil, 'treinamentos.visualizar', 1, GETDATE(), GETDATE() FROM dbo.perfil_permissoes pp
    WHERE pp.chave_permissao = 'onboarding.editar' AND pp.permitido = 1 AND pp.id_perfil NOT IN ('operador', 'candidato', 'funcionario')
      AND EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = 'treinamentos.visualizar')
      AND NOT EXISTS (SELECT 1 FROM dbo.perfil_permissoes e WHERE e.id_perfil = pp.id_perfil AND e.chave_permissao = 'treinamentos.visualizar');

IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL
    INSERT INTO dbo.perfil_permissoes (id_perfil, chave_permissao, permitido, criado_em, atualizado_em)
    SELECT pp.id_perfil, 'treinamentos.criar', 1, GETDATE(), GETDATE() FROM dbo.perfil_permissoes pp
    WHERE pp.chave_permissao = 'onboarding.editar' AND pp.permitido = 1 AND pp.id_perfil NOT IN ('operador', 'candidato', 'funcionario')
      AND EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = 'treinamentos.criar')
      AND NOT EXISTS (SELECT 1 FROM dbo.perfil_permissoes e WHERE e.id_perfil = pp.id_perfil AND e.chave_permissao = 'treinamentos.criar');

IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL
    INSERT INTO dbo.perfil_permissoes (id_perfil, chave_permissao, permitido, criado_em, atualizado_em)
    SELECT pp.id_perfil, 'treinamentos.editar', 1, GETDATE(), GETDATE() FROM dbo.perfil_permissoes pp
    WHERE pp.chave_permissao = 'onboarding.editar' AND pp.permitido = 1 AND pp.id_perfil NOT IN ('operador', 'candidato', 'funcionario')
      AND EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = 'treinamentos.editar')
      AND NOT EXISTS (SELECT 1 FROM dbo.perfil_permissoes e WHERE e.id_perfil = pp.id_perfil AND e.chave_permissao = 'treinamentos.editar');

IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL
    INSERT INTO dbo.perfil_permissoes (id_perfil, chave_permissao, permitido, criado_em, atualizado_em)
    SELECT pp.id_perfil, 'treinamentos.presenca', 1, GETDATE(), GETDATE() FROM dbo.perfil_permissoes pp
    WHERE pp.chave_permissao = 'onboarding.editar' AND pp.permitido = 1 AND pp.id_perfil NOT IN ('operador', 'candidato', 'funcionario')
      AND EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = 'treinamentos.presenca')
      AND NOT EXISTS (SELECT 1 FROM dbo.perfil_permissoes e WHERE e.id_perfil = pp.id_perfil AND e.chave_permissao = 'treinamentos.presenca');

IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL
    INSERT INTO dbo.perfil_permissoes (id_perfil, chave_permissao, permitido, criado_em, atualizado_em)
    SELECT pp.id_perfil, 'treinamentos.visualizar', 1, GETDATE(), GETDATE() FROM dbo.perfil_permissoes pp
    WHERE pp.chave_permissao = 'onboarding.criar' AND pp.permitido = 1 AND pp.id_perfil NOT IN ('operador', 'candidato', 'funcionario')
      AND EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = 'treinamentos.visualizar')
      AND NOT EXISTS (SELECT 1 FROM dbo.perfil_permissoes e WHERE e.id_perfil = pp.id_perfil AND e.chave_permissao = 'treinamentos.visualizar');

IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL
    INSERT INTO dbo.perfil_permissoes (id_perfil, chave_permissao, permitido, criado_em, atualizado_em)
    SELECT pp.id_perfil, 'treinamentos.criar', 1, GETDATE(), GETDATE() FROM dbo.perfil_permissoes pp
    WHERE pp.chave_permissao = 'onboarding.criar' AND pp.permitido = 1 AND pp.id_perfil NOT IN ('operador', 'candidato', 'funcionario')
      AND EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = 'treinamentos.criar')
      AND NOT EXISTS (SELECT 1 FROM dbo.perfil_permissoes e WHERE e.id_perfil = pp.id_perfil AND e.chave_permissao = 'treinamentos.criar');

IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL
    INSERT INTO dbo.perfil_permissoes (id_perfil, chave_permissao, permitido, criado_em, atualizado_em)
    SELECT pp.id_perfil, 'treinamentos.visualizar', 1, GETDATE(), GETDATE() FROM dbo.perfil_permissoes pp
    WHERE pp.chave_permissao = 'onboarding.gerenciar' AND pp.permitido = 1 AND pp.id_perfil NOT IN ('operador', 'candidato', 'funcionario')
      AND EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = 'treinamentos.visualizar')
      AND NOT EXISTS (SELECT 1 FROM dbo.perfil_permissoes e WHERE e.id_perfil = pp.id_perfil AND e.chave_permissao = 'treinamentos.visualizar');

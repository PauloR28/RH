-- Conecta - Treinamentos: tentativas de prova e 2a prova (V093). Aditiva e idempotente.
-- Gerada de rh_api/repositories/treinamentos_tentativas_schema.py (um teste garante que coincidem).

IF OBJECT_ID('dbo.treinamentos_tentativas', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.treinamentos_tentativas (
        id_tentativa INT IDENTITY(1,1) NOT NULL PRIMARY KEY,
        trilha_item_id INT NOT NULL,
        onboarding_id INT NOT NULL,
        numero TINYINT NOT NULL,
        id_usuario INT NOT NULL,
        prova_id INT NOT NULL,
        iniciada_em DATETIME NOT NULL DEFAULT GETDATE(),
        prazo_em DATETIME NOT NULL,
        respostas_json NVARCHAR(MAX) NULL,
        enviada_em DATETIME NULL,
        motivo NVARCHAR(20) NULL,
        pontos DECIMAL(7,2) NULL,
        total DECIMAL(7,2) NULL,
        nota DECIMAL(4,2) NULL,
        CONSTRAINT UQ_treinamentos_tentativas UNIQUE (trilha_item_id, onboarding_id, numero),
        CONSTRAINT CK_treinamentos_tentativas_numero CHECK (numero IN (1, 2))
    );
END;

IF OBJECT_ID('dbo.treinamentos_segundas', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.treinamentos_segundas (
        trilha_item_id INT NOT NULL,
        onboarding_id INT NOT NULL,
        disponivel_em DATETIME NOT NULL,
        liberada_por NVARCHAR(180) NULL,
        liberada_em DATETIME NOT NULL DEFAULT GETDATE(),
        CONSTRAINT PK_treinamentos_segundas PRIMARY KEY (trilha_item_id, onboarding_id)
    );
END;

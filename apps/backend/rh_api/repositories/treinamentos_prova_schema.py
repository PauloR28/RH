"""Prova por módulo (versões congeladas) e chamada por módulo (V092, 08/dez/2026). Gera
`infra/sql/migrations/V092__treinamentos_prova_chamada.sql` (um teste garante que coincidem). Aditiva e idempotente.

Sem chave estrangeira de propósito: editar ou remover módulo, treinamento ou atribuição nunca apaga o histórico.
"""

from __future__ import annotations


def schema_statements() -> list[str]:
    return [
        """IF OBJECT_ID('dbo.treinamentos_provas', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.treinamentos_provas (
        id_prova INT IDENTITY(1,1) NOT NULL PRIMARY KEY,
        trilha_id INT NOT NULL,
        trilha_item_id INT NOT NULL,
        versao INT NOT NULL,
        modulo_titulo NVARCHAR(255) NULL,
        nota_minima DECIMAL(4,2) NOT NULL,
        tempo_minutos INT NOT NULL,
        questoes_json NVARCHAR(MAX) NOT NULL,
        ativa BIT NOT NULL DEFAULT 1,
        criado_por NVARCHAR(180) NULL,
        criado_em DATETIME NOT NULL DEFAULT GETDATE(),
        CONSTRAINT UQ_treinamentos_provas_versao UNIQUE (trilha_item_id, versao)
    );
END;""",
        """IF OBJECT_ID('dbo.treinamentos_chamadas', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.treinamentos_chamadas (
        trilha_item_id INT NOT NULL,
        onboarding_id INT NOT NULL,
        trilha_id INT NOT NULL,
        id_usuario INT NULL,
        id_registro INT NULL,
        modulo_titulo NVARCHAR(255) NULL,
        data_modulo DATE NOT NULL,
        presente BIT NOT NULL,
        prova_id INT NULL,
        liberada_em DATETIME NULL,
        liberada_por NVARCHAR(180) NULL,
        registrado_por NVARCHAR(180) NULL,
        registrado_em DATETIME NOT NULL DEFAULT GETDATE(),
        atualizado_em DATETIME NOT NULL DEFAULT GETDATE(),
        CONSTRAINT PK_treinamentos_chamadas PRIMARY KEY (trilha_item_id, onboarding_id),
        CONSTRAINT CK_treinamentos_chamadas_liberada CHECK (prova_id IS NULL OR presente = 1)
    );
END;""",
    ]


def render_migration_sql() -> str:
    cabecalho = (
        "-- Conecta - Treinamentos: prova por modulo e chamada por modulo (V092). Aditiva e idempotente.\n"
        "-- Gerada de rh_api/repositories/treinamentos_prova_schema.py (um teste garante que coincidem).\n\n"
    )
    return cabecalho + "\n\n".join(schema_statements()) + "\n"

"""Chat interno, Etapa 3 (V074, 13/nov/2026): anexos. Fonte ÚNICA do DDL: `ensure_chat_v074(cursor)` roda no bootstrap (depois
da V073) e `render_migration_sql()` gera `infra/sql/migrations/V082__chat_anexos.sql` (um teste garante que coincidem).
Aditiva e idempotente. O arquivo fica fora do banco (services/chat_anexos.py); aqui só os metadados.

`situacao`: 'analise' (antivírus rodando) -> 'liberado' (pode baixar) ou 'bloqueado' (ameaça: arquivo na quarentena).
"""

from __future__ import annotations

_TABELA = """IF OBJECT_ID('dbo.chat_anexos', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.chat_anexos (
        id_anexo BIGINT IDENTITY(1,1) NOT NULL CONSTRAINT PK_chat_anexos PRIMARY KEY,
        id_mensagem BIGINT NOT NULL CONSTRAINT FK_chat_anexos_mensagem REFERENCES dbo.chat_mensagens(id_mensagem),
        nome_original NVARCHAR(255) NOT NULL,
        chave NVARCHAR(300) NOT NULL,
        mime NVARCHAR(120) NOT NULL,
        tamanho INT NOT NULL,
        sha256 CHAR(64) NOT NULL,
        situacao NVARCHAR(12) NOT NULL CONSTRAINT DF_chat_anexos_situacao DEFAULT 'analise',
        analise_detalhe NVARCHAR(400) NULL,
        analisado_em DATETIME2(0) NULL,
        criado_em DATETIME2(0) NOT NULL CONSTRAINT DF_chat_anexos_criado_em DEFAULT SYSUTCDATETIME(),
        CONSTRAINT CK_chat_anexos_situacao CHECK (situacao IN ('analise', 'liberado', 'bloqueado'))
    );
END;"""

_INDICE = (
    "IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_chat_anexos_mensagem' AND object_id = OBJECT_ID('dbo.chat_anexos'))\n"
    "BEGIN\n    CREATE INDEX IX_chat_anexos_mensagem ON dbo.chat_anexos(id_mensagem);\nEND;"
)


def schema_statements() -> list[str]:
    return [_TABELA, _INDICE]


def ensure_chat_v074(cursor) -> None:
    for instrucao in schema_statements():
        cursor.execute(instrucao)


def render_migration_sql() -> str:
    cabecalho = (
        "-- Conecta - Chat interno, Etapa 3 (V074): anexos. Aditiva e idempotente: nao altera nem remove dados existentes.\n"
        "-- Gerada de rh_api/repositories/chat_schema_v074.py (um teste garante que coincide com o bootstrap runtime).\n"
        "-- chat_anexos: metadados do arquivo (o arquivo fica fora do banco), SHA-256 e situacao da analise antivirus.\n\n"
    )
    return cabecalho + "\n\n".join(schema_statements()) + "\n"


def render_rollback_sql() -> str:
    return (
        "-- Rollback da V074 (Chat, anexos). Recusa se houver anexos; os arquivos ficam na pasta de uploads (subpasta chat).\n"
        "IF OBJECT_ID('dbo.chat_anexos', 'U') IS NOT NULL AND EXISTS (SELECT 1 FROM dbo.chat_anexos)\n"
        "    THROW 50000, 'Existem anexos no Chat: remova os dados manualmente antes do rollback.', 1;\n"
        "IF OBJECT_ID('dbo.chat_anexos', 'U') IS NOT NULL DROP TABLE dbo.chat_anexos;\n"
    )

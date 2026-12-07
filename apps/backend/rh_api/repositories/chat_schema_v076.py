"""Chat interno, Etapa 5 (V076, 13/nov/2026): curtir = "li" e relatório de leitura. Fonte ÚNICA do DDL: `ensure_chat_v076(cursor)`
roda no bootstrap (depois da V072) e `render_migration_sql()` gera `infra/sql/migrations/V084__chat_curtidas.sql` (um teste
garante que coincidem). Aditiva e idempotente.

`chat_curtidas`: 1 linha por (mensagem, pessoa).
  * `ativo` = curtida vigente (conta no número e tira o "pendente" dos Comunicados);
  * `primeira_leitura_em` = a PRIMEIRA confirmação de leitura, nunca muda (descurtir não apaga que a pessoa leu);
  * `curtido_em` / `descurtido_em` = o último movimento. Datas em UTC.
"""

from __future__ import annotations

_TABELA = """IF OBJECT_ID('dbo.chat_curtidas', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.chat_curtidas (
        id_mensagem BIGINT NOT NULL CONSTRAINT FK_chat_curtidas_mensagem REFERENCES dbo.chat_mensagens(id_mensagem),
        usuario NVARCHAR(180) NOT NULL,
        id_usuario INT NULL,
        ativo BIT NOT NULL CONSTRAINT DF_chat_curtidas_ativo DEFAULT 1,
        primeira_leitura_em DATETIME2(0) NOT NULL CONSTRAINT DF_chat_curtidas_primeira DEFAULT SYSUTCDATETIME(),
        curtido_em DATETIME2(0) NOT NULL CONSTRAINT DF_chat_curtidas_curtido_em DEFAULT SYSUTCDATETIME(),
        descurtido_em DATETIME2(0) NULL,
        CONSTRAINT PK_chat_curtidas PRIMARY KEY (id_mensagem, usuario)
    );
END;"""

_INDICE = (
    "IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_chat_curtidas_usuario' AND object_id = OBJECT_ID('dbo.chat_curtidas'))\n"
    "BEGIN\n    CREATE INDEX IX_chat_curtidas_usuario ON dbo.chat_curtidas(usuario, ativo) INCLUDE (id_mensagem);\nEND;"
)


def schema_statements() -> list[str]:
    return [_TABELA, _INDICE]


def ensure_chat_v076(cursor) -> None:
    for instrucao in schema_statements():
        cursor.execute(instrucao)


def render_migration_sql() -> str:
    cabecalho = (
        "-- Conecta - Chat interno, Etapa 5 (V076): curtir = li e relatorio de leitura. Aditiva e idempotente.\n"
        "-- Gerada de rh_api/repositories/chat_schema_v076.py (um teste garante que coincide com o bootstrap runtime).\n"
        "-- chat_curtidas: 1 linha por (mensagem, pessoa); primeira_leitura_em nunca muda (descurtir nao apaga a leitura).\n\n"
    )
    return cabecalho + "\n\n".join(schema_statements()) + "\n"


def render_rollback_sql() -> str:
    return (
        "-- Rollback da V076 (Chat, curtidas). Recusa se houver curtidas (sao confirmacoes de leitura).\n"
        "IF OBJECT_ID('dbo.chat_curtidas', 'U') IS NOT NULL AND EXISTS (SELECT 1 FROM dbo.chat_curtidas)\n"
        "    THROW 50000, 'Existem confirmacoes de leitura no Chat: exporte/remova os dados manualmente antes do rollback.', 1;\n"
        "IF OBJECT_ID('dbo.chat_curtidas', 'U') IS NOT NULL DROP TABLE dbo.chat_curtidas;\n"
    )

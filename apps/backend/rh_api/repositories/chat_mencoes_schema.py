"""Chat: marcar pessoas com @ (V096, 13/dez/2026). Fonte ÚNICA do DDL: `ensure_chat_mencoes(cursor)` roda no bootstrap e
`render_migration_sql()` gera `infra/sql/migrations/V096__chat_mencoes.sql` (um teste garante que coincidem). Aditiva e idempotente.

`chat_mensagem_mencoes`: 1 linha por pessoa marcada numa mensagem (`id_usuario` = usuarios.id_usuario). O texto da mensagem
não muda: continua com "@Nome" escrito; esta tabela diz QUEM foi marcado de verdade (para o selo "Te marcou" e o contador).
"""

from __future__ import annotations

_TABELA = """IF OBJECT_ID('dbo.chat_mensagem_mencoes', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.chat_mensagem_mencoes (
        id_mensagem BIGINT NOT NULL CONSTRAINT FK_chat_mencoes_mensagem REFERENCES dbo.chat_mensagens(id_mensagem),
        id_usuario INT NOT NULL,
        criado_em DATETIME2(0) NOT NULL CONSTRAINT DF_chat_mencoes_criado_em DEFAULT SYSUTCDATETIME(),
        CONSTRAINT PK_chat_mensagem_mencoes PRIMARY KEY (id_mensagem, id_usuario)
    );
    CREATE INDEX IX_chat_mencoes_usuario ON dbo.chat_mensagem_mencoes (id_usuario, id_mensagem);
END;"""


def schema_statements() -> list[str]:
    return [_TABELA]


def ensure_chat_mencoes(cursor) -> None:
    for instrucao in schema_statements():
        cursor.execute(instrucao)


def render_migration_sql() -> str:
    cabecalho = (
        "-- Conecta - Chat: marcar pessoas com @ (V096). Aditiva e idempotente.\n"
        "-- Gerada de rh_api/repositories/chat_mencoes_schema.py (um teste garante que coincide com o bootstrap runtime).\n\n"
    )
    return cabecalho + "\n\n".join(schema_statements()) + "\n"


def render_rollback_sql() -> str:
    return (
        "-- Rollback da V096. Mensagens ficam; so se perde o registro de quem foi marcado (o texto \"@Nome\" continua escrito).\n"
        "IF OBJECT_ID('dbo.chat_mensagem_mencoes', 'U') IS NOT NULL DROP TABLE dbo.chat_mensagem_mencoes;\n"
    )

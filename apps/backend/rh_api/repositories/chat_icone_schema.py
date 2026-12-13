"""Chat: ícone do topo escolhido pelo Administrador por operação (V097, 13/dez/2026). Fonte ÚNICA do DDL:
`ensure_chat_icone(cursor)` roda no bootstrap e `render_migration_sql()` gera `infra/sql/migrations/V097__chat_icone.sql`
(um teste garante que coincidem). Aditiva e idempotente.

`chat_unidade_config.icone`: nome do ícone (lista fixa do catálogo Phosphor, validada no servidor). NULL = ícone padrão do Chat.
"""

from __future__ import annotations

_COLUNA = """IF OBJECT_ID('dbo.chat_unidade_config', 'U') IS NOT NULL AND COL_LENGTH('dbo.chat_unidade_config', 'icone') IS NULL
BEGIN
    ALTER TABLE dbo.chat_unidade_config ADD icone NVARCHAR(30) NULL;
END;"""


def schema_statements() -> list[str]:
    return [_COLUNA]


def ensure_chat_icone(cursor) -> None:
    for instrucao in schema_statements():
        cursor.execute(instrucao)


def render_migration_sql() -> str:
    cabecalho = (
        "-- Conecta - Chat: icone do topo por operacao (V097). Aditiva e idempotente.\n"
        "-- Gerada de rh_api/repositories/chat_icone_schema.py (um teste garante que coincide com o bootstrap runtime).\n\n"
    )
    return cabecalho + "\n\n".join(schema_statements()) + "\n"


def render_rollback_sql() -> str:
    return (
        "-- Rollback da V097. Se perde so a escolha do icone (volta ao padrao).\n"
        "IF COL_LENGTH('dbo.chat_unidade_config', 'icone') IS NOT NULL ALTER TABLE dbo.chat_unidade_config DROP COLUMN icone;\n"
    )

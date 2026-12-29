"""Chat: conversa direta "Pessoas específicas" (V100, 29/dez/2026). Fonte ÚNICA do DDL: `ensure_chat_dm_especificas(cursor)`
roda na primeira necessidade do Chat e `render_migration_sql()` gera `infra/sql/migrations/V100__chat_dm_especificas.sql`
(um teste garante que coincidem). Aditiva e idempotente: nenhum dado é apagado nem reescrito.

  * `chat_unidade_config.regra_dm` passa a aceitar 'especificas' (a antiga 'so_supervisor' continua válida e vale o mesmo
    que 'especificas' sem ninguém escolhido, então as Unidades já configuradas não mudam de comportamento).
  * `chat_unidade_config.dm_pessoas` / `dm_perfis`: listas JSON (ids de pessoas e chaves de cargos) que podem conversar direto
    com qualquer pessoa da Unidade além do vínculo operador/supervisor. NULL = ninguém escolhido.
"""

from __future__ import annotations

_COLUNAS = """IF OBJECT_ID('dbo.chat_unidade_config', 'U') IS NOT NULL AND COL_LENGTH('dbo.chat_unidade_config', 'dm_pessoas') IS NULL
BEGIN
    ALTER TABLE dbo.chat_unidade_config ADD dm_pessoas NVARCHAR(MAX) NULL, dm_perfis NVARCHAR(MAX) NULL;
END;"""

_REGRA = (
    "IF OBJECT_ID('dbo.chat_unidade_config', 'U') IS NOT NULL AND NOT EXISTS (SELECT 1 FROM sys.check_constraints "
    "WHERE name = 'CK_chat_unidade_config_regra_dm' AND definition LIKE '%especificas%')\n"
    "BEGIN\n"
    "    IF EXISTS (SELECT 1 FROM sys.check_constraints WHERE name = 'CK_chat_unidade_config_regra_dm') "
    "ALTER TABLE dbo.chat_unidade_config DROP CONSTRAINT CK_chat_unidade_config_regra_dm;\n"
    "    ALTER TABLE dbo.chat_unidade_config ADD CONSTRAINT CK_chat_unidade_config_regra_dm "
    "CHECK (regra_dm IN ('so_supervisor', 'especificas', 'livre', 'desligada'));\n"
    "END;"
)


def schema_statements() -> list[str]:
    return [_COLUNAS, _REGRA]


def ensure_chat_dm_especificas(cursor) -> None:
    for instrucao in schema_statements():
        cursor.execute(instrucao)


def render_migration_sql() -> str:
    cabecalho = (
        "-- Conecta - Chat: conversa direta 'Pessoas especificas' (V100). Aditiva e idempotente: nao remove nem reescreve dados.\n"
        "-- Gerada de rh_api/repositories/chat_dm_especificas_schema.py (um teste garante que coincide com o bootstrap runtime).\n\n"
    )
    return cabecalho + "\n\n".join(schema_statements()) + "\n"


def render_rollback_sql() -> str:
    return (
        "-- Rollback da V100. Unidades em 'especificas' voltam a 'so_supervisor' e se perde so a lista de pessoas/cargos escolhidos.\n"
        "IF OBJECT_ID('dbo.chat_unidade_config', 'U') IS NOT NULL\n"
        "BEGIN\n"
        "    UPDATE dbo.chat_unidade_config SET regra_dm = 'so_supervisor' WHERE regra_dm = 'especificas';\n"
        "    IF EXISTS (SELECT 1 FROM sys.check_constraints WHERE name = 'CK_chat_unidade_config_regra_dm') "
        "ALTER TABLE dbo.chat_unidade_config DROP CONSTRAINT CK_chat_unidade_config_regra_dm;\n"
        "    ALTER TABLE dbo.chat_unidade_config ADD CONSTRAINT CK_chat_unidade_config_regra_dm "
        "CHECK (regra_dm IN ('so_supervisor', 'livre', 'desligada'));\n"
        "    IF COL_LENGTH('dbo.chat_unidade_config', 'dm_pessoas') IS NOT NULL ALTER TABLE dbo.chat_unidade_config DROP COLUMN dm_pessoas, dm_perfis;\n"
        "END;\n"
    )

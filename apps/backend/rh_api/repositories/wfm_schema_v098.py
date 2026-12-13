"""Schema V098 do WFM: escala sem restrição de perfil dos participantes.

Fonte ÚNICA do DDL: `ensure_wfm_v098(cursor)` roda no bootstrap (e na primeira necessidade, pelo repositório) e
`render_migration_sql()` gera `infra/sql/migrations/V098__wfm_participantes_todos_perfis.sql`. Aditiva e idempotente.

  * wfm_operacao_config.participantes_todos_perfis   1 = qualquer pessoa ativa vinculada à operação entra na escala, sem
                                                     distinção de perfil (Administrador, Supervisor, BKO...). 0 (padrão) =
                                                     regra de antes: só Operadores (e, nas escalas criadas do TI, os Técnicos).
"""

from __future__ import annotations

_TABELA, _COLUNA = "wfm_operacao_config", "participantes_todos_perfis"
_DEFINICAO = "BIT NOT NULL CONSTRAINT DF_wfm_operacao_config_part_todos DEFAULT 0"


def schema_statements() -> list[str]:
    return [
        f"IF OBJECT_ID('dbo.{_TABELA}', 'U') IS NOT NULL AND COL_LENGTH('dbo.{_TABELA}', '{_COLUNA}') IS NULL\n"
        f"BEGIN\n    ALTER TABLE dbo.{_TABELA} ADD {_COLUNA} {_DEFINICAO};\nEND;"
    ]


def ensure_wfm_v098(cursor) -> None:
    for instrucao in schema_statements():
        cursor.execute(instrucao)


def render_migration_sql() -> str:
    cabecalho = (
        "-- Conecta - WFM V098: escala sem restricao de perfil dos participantes (opcional por escala).\n"
        "-- Aditiva e idempotente. Gerada de rh_api/repositories/wfm_schema_v098.py (um teste garante que coincide com o bootstrap).\n\n"
    )
    return cabecalho + "\n\n".join(schema_statements()) + "\n"


def render_rollback_sql() -> str:
    return (
        "-- Rollback da V098. Remove a coluna aditiva (a opcao 'todos os perfis' das escalas e perdida).\n"
        f"IF COL_LENGTH('dbo.{_TABELA}', '{_COLUNA}') IS NOT NULL\nBEGIN\n"
        "    ALTER TABLE dbo.wfm_operacao_config DROP CONSTRAINT DF_wfm_operacao_config_part_todos;\n"
        f"    ALTER TABLE dbo.{_TABELA} DROP COLUMN {_COLUNA};\nEND;\n"
    )

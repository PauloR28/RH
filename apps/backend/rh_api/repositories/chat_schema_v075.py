"""Chat interno, Etapa 4 (V075, 13/nov/2026): conversa direta (DM). Fonte ÚNICA do DDL: `ensure_chat_v075(cursor)` roda no
bootstrap (depois da V072) e `render_migration_sql()` gera `infra/sql/migrations/V083__chat_conversa_direta.sql` (um teste garante
que coincidem). Aditiva e idempotente.

  * `chat_unidade_config.regra_dm` — 'so_supervisor' (padrão; também quando a Unidade não tem linha), 'livre' ou 'desligada'.
  * DM = `chat_canais` com tipo 'direta' e nome interno `dm:<menor id>:<maior id>`: a restrição UQ (unidade, nome) que já existe
    garante 1 DM por par e por Unidade. Mensagens, leitura, edição, resposta e anexos são os mesmos dos canais.
  * `chat_canal_membros` — as 2 pessoas da DM (só elas leem e recebem pelo tempo real).
"""

from __future__ import annotations

REGRAS_DM = ("so_supervisor", "livre", "desligada")

_CONFIG = """IF OBJECT_ID('dbo.chat_unidade_config', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.chat_unidade_config (
        unidade NVARCHAR(60) NOT NULL CONSTRAINT PK_chat_unidade_config PRIMARY KEY,
        regra_dm NVARCHAR(16) NOT NULL CONSTRAINT DF_chat_unidade_config_regra_dm DEFAULT 'so_supervisor',
        atualizado_por NVARCHAR(180) NULL,
        atualizado_em DATETIME2(0) NOT NULL CONSTRAINT DF_chat_unidade_config_atualizado_em DEFAULT SYSUTCDATETIME(),
        CONSTRAINT CK_chat_unidade_config_regra_dm CHECK (regra_dm IN ('so_supervisor', 'livre', 'desligada'))
    );
END;"""

_MEMBROS = """IF OBJECT_ID('dbo.chat_canal_membros', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.chat_canal_membros (
        id_canal INT NOT NULL CONSTRAINT FK_chat_canal_membros_canal REFERENCES dbo.chat_canais(id_canal),
        id_usuario INT NOT NULL,
        login NVARCHAR(180) NOT NULL,
        criado_em DATETIME2(0) NOT NULL CONSTRAINT DF_chat_canal_membros_criado_em DEFAULT SYSUTCDATETIME(),
        CONSTRAINT PK_chat_canal_membros PRIMARY KEY (id_canal, id_usuario)
    );
END;"""

_INDICE = (
    "IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_chat_canal_membros_usuario' AND object_id = OBJECT_ID('dbo.chat_canal_membros'))\n"
    "BEGIN\n    CREATE INDEX IX_chat_canal_membros_usuario ON dbo.chat_canal_membros(id_usuario, id_canal);\nEND;"
)

# O tipo 'direta' passa a valer em chat_canais (a restrição da V072 só aceitava conversa/comunicados). Só amplia.
_TIPO = (
    "IF OBJECT_ID('dbo.chat_canais', 'U') IS NOT NULL AND NOT EXISTS (SELECT 1 FROM sys.check_constraints "
    "WHERE name = 'CK_chat_canais_tipo' AND definition LIKE '%direta%')\n"
    "BEGIN\n"
    "    IF OBJECT_ID('dbo.CK_chat_canais_tipo', 'C') IS NOT NULL ALTER TABLE dbo.chat_canais DROP CONSTRAINT CK_chat_canais_tipo;\n"
    "    ALTER TABLE dbo.chat_canais ADD CONSTRAINT CK_chat_canais_tipo CHECK (tipo IN ('conversa', 'comunicados', 'direta'));\n"
    "END;"
)


def schema_statements() -> list[str]:
    return [_CONFIG, _MEMBROS, _INDICE, _TIPO]


def ensure_chat_v075(cursor) -> None:
    for instrucao in schema_statements():
        cursor.execute(instrucao)


def render_migration_sql() -> str:
    cabecalho = (
        "-- Conecta - Chat interno, Etapa 4 (V075): conversa direta (DM). Aditiva e idempotente: nao remove dados.\n"
        "-- Gerada de rh_api/repositories/chat_schema_v075.py (um teste garante que coincide com o bootstrap runtime).\n"
        "-- chat_unidade_config (regra de DM por Unidade, padrao so_supervisor), chat_canal_membros (as 2 pessoas da DM)\n"
        "-- e o tipo 'direta' aceito em chat_canais. Depende da V072.\n\n"
    )
    return cabecalho + "\n\n".join(schema_statements()) + "\n"


def render_rollback_sql() -> str:
    return (
        "-- Rollback da V075 (Chat, conversa direta). Recusa se houver DM; volta a restricao de tipo da V072.\n"
        "IF OBJECT_ID('dbo.chat_canais', 'U') IS NOT NULL AND EXISTS (SELECT 1 FROM dbo.chat_canais WHERE tipo = 'direta')\n"
        "    THROW 50000, 'Existem conversas diretas no Chat: remova os dados manualmente antes do rollback.', 1;\n"
        "IF OBJECT_ID('dbo.chat_canal_membros', 'U') IS NOT NULL DROP TABLE dbo.chat_canal_membros;\n"
        "IF OBJECT_ID('dbo.chat_unidade_config', 'U') IS NOT NULL DROP TABLE dbo.chat_unidade_config;\n"
        "IF OBJECT_ID('dbo.CK_chat_canais_tipo', 'C') IS NOT NULL ALTER TABLE dbo.chat_canais DROP CONSTRAINT CK_chat_canais_tipo;\n"
        "IF OBJECT_ID('dbo.chat_canais', 'U') IS NOT NULL\n"
        "    ALTER TABLE dbo.chat_canais ADD CONSTRAINT CK_chat_canais_tipo CHECK (tipo IN ('conversa', 'comunicados'));\n"
    )

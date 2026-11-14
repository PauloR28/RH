"""Chat interno, Etapa 7 (V077, 14/nov/2026): prazo de guarda das mensagens (LGPD). Fonte ÚNICA do DDL:
`ensure_chat_v077(cursor)` roda no bootstrap (depois da V072) e `render_migration_sql()` gera
`infra/sql/migrations/V077__chat_retencao.sql` (um teste garante que coincidem). Aditiva e idempotente.

`chat_config`: 1 linha só (id = 1). `retencao_meses` = prazo de guarda do chat todo (padrão 4, decidido pelo Paulo).
`chat_retencao_execucoes`: 1 linha por execução da rotina diária, SEM conteúdo (só números, o corte e o nome do arquivo).
Índice em `chat_mensagens(criado_em)` para a rotina achar as vencidas sem varrer a tabela.
"""

from __future__ import annotations

_CONFIG = """IF OBJECT_ID('dbo.chat_config', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.chat_config (
        id TINYINT NOT NULL CONSTRAINT PK_chat_config PRIMARY KEY,
        retencao_meses INT NOT NULL CONSTRAINT DF_chat_config_retencao DEFAULT 4,
        atualizado_por NVARCHAR(180) NULL,
        atualizado_em DATETIME2(0) NOT NULL CONSTRAINT DF_chat_config_atualizado_em DEFAULT SYSUTCDATETIME(),
        CONSTRAINT CK_chat_config_id CHECK (id = 1),
        CONSTRAINT CK_chat_config_retencao CHECK (retencao_meses IN (2, 4, 6, 12))
    );
END;"""

_SEMENTE = """IF NOT EXISTS (SELECT 1 FROM dbo.chat_config WHERE id = 1)
BEGIN
    INSERT INTO dbo.chat_config (id, retencao_meses) VALUES (1, 4);
END;"""

_EXECUCOES = """IF OBJECT_ID('dbo.chat_retencao_execucoes', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.chat_retencao_execucoes (
        id_execucao INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_chat_retencao_execucoes PRIMARY KEY,
        executado_em DATETIME2(0) NOT NULL CONSTRAINT DF_chat_retencao_exec_em DEFAULT SYSUTCDATETIME(),
        retencao_meses INT NOT NULL,
        corte DATETIME2(0) NOT NULL,
        mensagens INT NOT NULL CONSTRAINT DF_chat_retencao_exec_msg DEFAULT 0,
        anexos INT NOT NULL CONSTRAINT DF_chat_retencao_exec_anx DEFAULT 0,
        arquivos NVARCHAR(1000) NULL,
        situacao NVARCHAR(8) NOT NULL,
        detalhe NVARCHAR(400) NULL,
        CONSTRAINT CK_chat_retencao_exec_situacao CHECK (situacao IN ('ok', 'falha'))
    );
END;"""

_INDICE = (
    "IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_chat_mensagens_criado_em' AND object_id = OBJECT_ID('dbo.chat_mensagens'))\n"
    "BEGIN\n    CREATE INDEX IX_chat_mensagens_criado_em ON dbo.chat_mensagens(criado_em) INCLUDE (id_canal);\nEND;"
)


def schema_statements() -> list[str]:
    return [_CONFIG, _SEMENTE, _EXECUCOES, _INDICE]


def ensure_chat_v077(cursor) -> None:
    for instrucao in schema_statements():
        cursor.execute(instrucao)


def render_migration_sql() -> str:
    cabecalho = (
        "-- Conecta - Chat interno, Etapa 7 (V077): prazo de guarda das mensagens (LGPD). Aditiva e idempotente.\n"
        "-- Gerada de rh_api/repositories/chat_schema_v077.py (um teste garante que coincide com o bootstrap runtime).\n"
        "-- chat_config: 1 linha, prazo padrao 4 meses. chat_retencao_execucoes: registro sem conteudo de cada execucao.\n\n"
    )
    return cabecalho + "\n\n".join(schema_statements()) + "\n"


def render_rollback_sql() -> str:
    return (
        "-- Rollback da V077 (Chat, prazo de guarda). Remove so a configuracao e o registro das execucoes;\n"
        "-- mensagens ja apagadas pela rotina NAO voltam (estao nos arquivos de chat-arquivo, que entram no backup).\n"
        "IF EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_chat_mensagens_criado_em' AND object_id = OBJECT_ID('dbo.chat_mensagens'))\n"
        "    DROP INDEX IX_chat_mensagens_criado_em ON dbo.chat_mensagens;\n"
        "IF OBJECT_ID('dbo.chat_retencao_execucoes', 'U') IS NOT NULL DROP TABLE dbo.chat_retencao_execucoes;\n"
        "IF OBJECT_ID('dbo.chat_config', 'U') IS NOT NULL DROP TABLE dbo.chat_config;\n"
    )

"""Chat interno, Etapa 2 (V073, 13/nov/2026): canais configuráveis e edição de mensagem. Fonte ÚNICA do DDL:
`ensure_chat_v073(cursor)` roda no bootstrap (depois da V072) e `render_migration_sql()` gera
`infra/sql/migrations/V081__chat_canais_edicao.sql` (um teste garante que coincidem). Aditiva e idempotente.

  * `chat_canais.quem_ve`        — JSON com os perfis que veem o canal; NULL = todos da Unidade.
  * `chat_canais.permite_anexos` — 1 = aceita anexos (padrão; o Geral também pode desligar). Usada na etapa de anexos.
  * `chat_canais.padrao`         — 1 = o canal "Geral" da Unidade (não arquiva, não renomeia, todos veem e enviam).
  * `chat_canais.arquivado_*`, `atualizado_*` — arquivar não apaga mensagens; o canal some da conversa e pode voltar.
  * `chat_mensagens_historico`   — versão anterior de cada edição (quem editou e quando, em UTC).
Nenhum canal de operação específica é criado aqui: canais além do Geral são só configuração (rotas /chat/admin/*).
"""

from __future__ import annotations

_COLUNAS: list[tuple[str, str, str]] = [
    # tabela, coluna, definição
    ("chat_canais", "quem_ve", "NVARCHAR(400) NULL"),
    ("chat_canais", "permite_anexos", "BIT NOT NULL CONSTRAINT DF_chat_canais_permite_anexos DEFAULT 1"),
    ("chat_canais", "padrao", "BIT NOT NULL CONSTRAINT DF_chat_canais_padrao DEFAULT 0"),
    ("chat_canais", "arquivado_em", "DATETIME2(0) NULL"),
    ("chat_canais", "arquivado_por", "NVARCHAR(180) NULL"),
    ("chat_canais", "atualizado_em", "DATETIME2(0) NULL"),
    ("chat_canais", "atualizado_por", "NVARCHAR(180) NULL"),
]

_HISTORICO = """IF OBJECT_ID('dbo.chat_mensagens_historico', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.chat_mensagens_historico (
        id_historico BIGINT IDENTITY(1,1) NOT NULL CONSTRAINT PK_chat_mensagens_historico PRIMARY KEY,
        id_mensagem BIGINT NOT NULL CONSTRAINT FK_chat_historico_mensagem REFERENCES dbo.chat_mensagens(id_mensagem),
        texto_anterior NVARCHAR(4000) NOT NULL,
        editado_por NVARCHAR(180) NOT NULL,
        editado_em DATETIME2(3) NOT NULL CONSTRAINT DF_chat_historico_editado_em DEFAULT SYSUTCDATETIME()
    );
END;"""

_INDICE_HISTORICO = (
    "IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_chat_historico_mensagem' AND object_id = OBJECT_ID('dbo.chat_mensagens_historico'))\n"
    "BEGIN\n    CREATE INDEX IX_chat_historico_mensagem ON dbo.chat_mensagens_historico(id_mensagem, id_historico);\nEND;"
)

# O "Geral" semeado pela V072 passa a ser o canal padrão da Unidade (só os que ainda não foram marcados).
SQL_MARCAR_GERAL = "UPDATE dbo.chat_canais SET padrao = 1 WHERE nome = N'Geral' AND criado_por = N'V072' AND padrao = 0;"


def _coluna_sql(tabela: str, coluna: str, definicao: str) -> str:
    return (
        f"IF OBJECT_ID('dbo.{tabela}', 'U') IS NOT NULL AND COL_LENGTH('dbo.{tabela}', '{coluna}') IS NULL\n"
        f"    ALTER TABLE dbo.{tabela} ADD {coluna} {definicao};"
    )


def schema_statements() -> list[str]:
    instrucoes = [_coluna_sql(*item) for item in _COLUNAS]
    instrucoes.append(_HISTORICO)
    instrucoes.append(_INDICE_HISTORICO)
    # EXEC: a coluna `padrao` pode ter acabado de nascer neste mesmo lote (o SQL Server compila o lote inteiro antes).
    instrucoes.append(
        "IF OBJECT_ID('dbo.chat_canais', 'U') IS NOT NULL AND COL_LENGTH('dbo.chat_canais', 'padrao') IS NOT NULL\n"
        f"    EXEC(N'{SQL_MARCAR_GERAL.replace(chr(39), chr(39) * 2)}');"
    )
    return instrucoes


def ensure_chat_v073(cursor) -> None:
    for instrucao in schema_statements():
        cursor.execute(instrucao)


def render_migration_sql() -> str:
    cabecalho = (
        "-- Conecta - Chat interno, Etapa 2 (V073). Aditiva e idempotente: nao altera nem remove dados existentes.\n"
        "-- Gerada de rh_api/repositories/chat_schema_v073.py (um teste garante que coincide com o bootstrap runtime).\n"
        "-- chat_canais: quem_ve (perfis), permite_anexos, padrao (canal Geral), arquivamento e ultima alteracao;\n"
        "-- chat_mensagens_historico: versao anterior de cada edicao. Depende da V072.\n\n"
    )
    return cabecalho + "\n\n".join(schema_statements()) + "\n"


def render_rollback_sql() -> str:
    linhas = [
        "-- Rollback da V073 (Chat, Etapa 2). Remove o historico de edicoes e as colunas novas de chat_canais.\n",
        "IF OBJECT_ID('dbo.chat_mensagens_historico', 'U') IS NOT NULL DROP TABLE dbo.chat_mensagens_historico;\n",
        "IF OBJECT_ID('dbo.DF_chat_canais_padrao', 'D') IS NOT NULL ALTER TABLE dbo.chat_canais DROP CONSTRAINT DF_chat_canais_padrao;\n",
        "IF OBJECT_ID('dbo.DF_chat_canais_permite_anexos', 'D') IS NOT NULL ALTER TABLE dbo.chat_canais DROP CONSTRAINT DF_chat_canais_permite_anexos;\n",
    ]
    for tabela, coluna, _d in reversed(_COLUNAS):
        linhas.append(f"IF COL_LENGTH('dbo.{tabela}', '{coluna}') IS NOT NULL ALTER TABLE dbo.{tabela} DROP COLUMN {coluna};\n")
    return "".join(linhas)

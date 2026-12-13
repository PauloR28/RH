"""Chat: quem vê e quem envia por PESSOA e por EQUIPE (V095, 13/dez/2026). Fonte ÚNICA do DDL: `ensure_chat_acesso(cursor)`
roda no bootstrap e `render_migration_sql()` gera `infra/sql/migrations/V095__chat_acesso_pessoas_equipes.sql` (um teste
garante que coincidem). Aditiva e idempotente.

`chat_canal_acesso`: 1 linha por escolha. `papel` = 've' (quem vê) ou 'envia'; `tipo` = 'pessoa' (`ref` = usuarios.id_usuario)
ou 'equipe' (`ref` = equipes_operacao.id_equipe). Os CARGOS continuam em `chat_canais.quem_ve` / `quem_envia` (JSON): vê quem
tem qualquer um dos três (cargo, pessoa ou equipe). Tirar a pessoa = apagar a linha; o canal some para ela.
"""

from __future__ import annotations

_TABELA = """IF OBJECT_ID('dbo.chat_canal_acesso', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.chat_canal_acesso (
        id_canal INT NOT NULL CONSTRAINT FK_chat_canal_acesso_canal REFERENCES dbo.chat_canais(id_canal),
        papel NVARCHAR(5) NOT NULL,
        tipo NVARCHAR(6) NOT NULL,
        ref INT NOT NULL,
        criado_por NVARCHAR(180) NULL,
        criado_em DATETIME2(0) NOT NULL CONSTRAINT DF_chat_canal_acesso_criado_em DEFAULT SYSUTCDATETIME(),
        CONSTRAINT PK_chat_canal_acesso PRIMARY KEY (id_canal, papel, tipo, ref),
        CONSTRAINT CK_chat_canal_acesso_papel CHECK (papel IN ('ve', 'envia')),
        CONSTRAINT CK_chat_canal_acesso_tipo CHECK (tipo IN ('pessoa', 'equipe'))
    );
END;"""


def schema_statements() -> list[str]:
    return [_TABELA]


def ensure_chat_acesso(cursor) -> None:
    for instrucao in schema_statements():
        cursor.execute(instrucao)


def render_migration_sql() -> str:
    cabecalho = (
        "-- Conecta - Chat: quem ve e quem envia por pessoa e por equipe (V095). Aditiva e idempotente.\n"
        "-- Gerada de rh_api/repositories/chat_acesso_schema.py (um teste garante que coincide com o bootstrap runtime).\n\n"
    )
    return cabecalho + "\n\n".join(schema_statements()) + "\n"


def render_rollback_sql() -> str:
    return (
        "-- Rollback da V095. Canais e mensagens ficam; canais que dependiam de pessoas/equipes escolhidas passam a valer so\n"
        "-- pelos cargos que ja estavam gravados (podem ficar sem ninguem ate alguem editar o canal).\n"
        "IF OBJECT_ID('dbo.chat_canal_acesso', 'U') IS NOT NULL DROP TABLE dbo.chat_canal_acesso;\n"
    )

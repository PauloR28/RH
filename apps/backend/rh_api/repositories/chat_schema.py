"""Schema do Chat interno, Etapa 1 (V072, 13/nov/2026). Fonte ÚNICA do DDL: `ensure_chat_schema(cursor)` roda no bootstrap e
`render_migration_sql()` gera `infra/sql/migrations/V082__chat_interno.sql` (um teste garante que coincidem).

Aditivo e idempotente; nada existente é alterado ou removido.

  * `chat_canais`    — canal de uma Unidade (operação ou setor, `dbo.operacoes.chave`). Tipo `conversa` ou `comunicados`;
                       `quem_envia` = JSON com a lista de perfis que podem escrever, NULL = todos da unidade.
  * `chat_mensagens` — mensagens do canal. O nome e o cargo do autor ficam gravados como estavam no envio (o histórico não
                       muda se a pessoa mudar de cargo). `apagado_em`/`editado_em` existem para as próximas etapas.
  * `chat_leitura`   — última mensagem lida por pessoa e canal (contador de não lidas).
Datas em UTC (`SYSUTCDATETIME()`); a tela converte para a hora local. Códigos de tipo são ASCII no banco.
Semente: cada Unidade ativa ganha 1 canal "Geral" (conversa, todos enviam).
"""

from __future__ import annotations

from ..modulos_catalogo import abre_modulo_padrao, modulo_dono_padrao

TIPOS_CANAL = ("conversa", "comunicados")
CANAL_PADRAO = "Geral"

_TABELAS: list[tuple[str, str]] = [
    (
        "chat_canais",
        """
        id_canal INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_chat_canais PRIMARY KEY,
        unidade NVARCHAR(60) NOT NULL,
        nome NVARCHAR(80) NOT NULL,
        tipo NVARCHAR(12) NOT NULL CONSTRAINT DF_chat_canais_tipo DEFAULT 'conversa',
        quem_envia NVARCHAR(400) NULL,
        ativo BIT NOT NULL CONSTRAINT DF_chat_canais_ativo DEFAULT 1,
        criado_por NVARCHAR(180) NULL,
        criado_em DATETIME2(0) NOT NULL CONSTRAINT DF_chat_canais_criado_em DEFAULT SYSUTCDATETIME(),
        CONSTRAINT UQ_chat_canais UNIQUE (unidade, nome),
        CONSTRAINT CK_chat_canais_tipo CHECK (tipo IN ('conversa', 'comunicados'))
        """,
    ),
    (
        "chat_mensagens",
        """
        id_mensagem BIGINT IDENTITY(1,1) NOT NULL CONSTRAINT PK_chat_mensagens PRIMARY KEY,
        id_canal INT NOT NULL CONSTRAINT FK_chat_mensagens_canal REFERENCES dbo.chat_canais(id_canal),
        autor_id INT NULL,
        autor_login NVARCHAR(180) NOT NULL,
        autor_nome NVARCHAR(180) NOT NULL,
        autor_cargo NVARCHAR(120) NULL,
        texto NVARCHAR(4000) NOT NULL,
        responde_a BIGINT NULL CONSTRAINT FK_chat_mensagens_responde REFERENCES dbo.chat_mensagens(id_mensagem),
        criado_em DATETIME2(3) NOT NULL CONSTRAINT DF_chat_mensagens_criado_em DEFAULT SYSUTCDATETIME(),
        editado_em DATETIME2(3) NULL,
        apagado_em DATETIME2(3) NULL
        """,
    ),
    (
        "chat_leitura",
        """
        usuario NVARCHAR(180) NOT NULL,
        id_canal INT NOT NULL CONSTRAINT FK_chat_leitura_canal REFERENCES dbo.chat_canais(id_canal),
        ultima_mensagem_lida BIGINT NOT NULL CONSTRAINT DF_chat_leitura_ultima DEFAULT 0,
        atualizado_em DATETIME2(0) NOT NULL CONSTRAINT DF_chat_leitura_atualizado_em DEFAULT SYSUTCDATETIME(),
        CONSTRAINT PK_chat_leitura PRIMARY KEY (usuario, id_canal)
        """,
    ),
]

# nome, tabela, colunas
_INDICES: list[tuple[str, str, str]] = [
    ("IX_chat_mensagens_canal_id", "chat_mensagens", "id_canal, id_mensagem"),
    ("IX_chat_canais_unidade", "chat_canais", "unidade, ativo"),
]

# Canal "Geral" para toda Unidade ativa que ainda não tem um (também roda ao listar canais: Unidade nova ganha o seu).
SQL_SEMEAR_GERAL = (
    "INSERT INTO dbo.chat_canais (unidade, nome, tipo, quem_envia, ativo, criado_por) "
    "SELECT o.chave, N'Geral', 'conversa', NULL, 1, N'V072' FROM dbo.operacoes o "
    "WHERE o.ativo = 1 AND o.chave IS NOT NULL AND LTRIM(RTRIM(o.chave)) <> N'' "
    "AND NOT EXISTS (SELECT 1 FROM dbo.chat_canais c WHERE c.unidade = o.chave AND c.nome = N'Geral');"
)


def _create_table_sql(nome: str, corpo: str) -> str:
    corpo_limpo = "\n".join(linha.rstrip() for linha in corpo.strip("\n").rstrip().splitlines())
    return f"IF OBJECT_ID('dbo.{nome}', 'U') IS NULL\nBEGIN\n    CREATE TABLE dbo.{nome} (\n{corpo_limpo}\n    );\nEND;"


def _index_sql(nome: str, tabela: str, colunas: str) -> str:
    return (
        f"IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = '{nome}' AND object_id = OBJECT_ID('dbo.{tabela}'))\n"
        f"BEGIN\n    CREATE INDEX {nome} ON dbo.{tabela}({colunas});\nEND;"
    )


def _nstr(texto: str) -> str:
    """Literal NVARCHAR 100% ASCII (acentos viram NCHAR), imune à página de código do sqlcmd (ver diario_schema._nstr)."""
    partes, atual = [], ""
    for ch in texto:
        if ord(ch) < 128:
            atual += ch.replace("'", "''")
        else:
            if atual:
                partes.append(f"N'{atual}'")
                atual = ""
            partes.append(f"NCHAR({ord(ch)})")
    if atual or not partes:
        partes.append(f"N'{atual}'")
    return " + ".join(partes)


# A V082 já está aplicada e é imutável: só estas duas. Chaves chat.* novas têm migration própria (ex.: V089).
_CHAVES_V082 = ("chat.usar", "chat.administrar")


def _permissoes_chat() -> list:
    from ..rbac import PERMISSION_DEFINITIONS

    return [d for chave, d in PERMISSION_DEFINITIONS.items() if chave in _CHAVES_V082]


def _perfis_iniciais() -> list[tuple[str, str]]:
    from ..rbac import ROLE_PERMISSIONS

    return [(perfil, chave) for perfil, chaves in sorted(ROLE_PERMISSIONS.items()) for chave in sorted(chaves) if chave in _CHAVES_V082]


def schema_statements() -> list[str]:
    instrucoes = [_create_table_sql(nome, corpo) for nome, corpo in _TABELAS]
    instrucoes += [_index_sql(*item) for item in _INDICES]
    instrucoes.append("IF OBJECT_ID('dbo.operacoes', 'U') IS NOT NULL\n    " + SQL_SEMEAR_GERAL)
    # Permissões: só insere quando falta; nunca sobrescreve dono/abre_modulo nem o que o admin marcou em Perfis.
    for d in _permissoes_chat():
        dono = modulo_dono_padrao(d.key, d.module)
        abre = 1 if abre_modulo_padrao(d.key) else 0
        instrucoes.append(
            "IF OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL\n"
            "BEGIN\n"
            f"    IF NOT EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = '{d.key}')\n"
            "        INSERT INTO dbo.permissoes (chave, modulo, descricao, critica, criado_em)\n"
            f"        VALUES ('{d.key}', {_nstr(d.module)}, {_nstr(d.description)}, {1 if d.critical else 0}, GETDATE());\n"
            "END;"
        )
        instrucoes.append(
            "IF COL_LENGTH('dbo.permissoes', 'modulo_dono') IS NOT NULL\n"
            f"    EXEC(N'UPDATE dbo.permissoes SET modulo_dono = ''{dono}'', abre_modulo = {abre} "
            f"WHERE chave = ''{d.key}'' AND modulo_dono IS NULL;');"
        )
    for perfil, chave in _perfis_iniciais():
        instrucoes.append(
            "IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL AND OBJECT_ID('dbo.perfis', 'U') IS NOT NULL AND OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL\n"
            "BEGIN\n"
            f"    IF EXISTS (SELECT 1 FROM dbo.perfis WHERE id_perfil = '{perfil}')\n"
            f"       AND EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = '{chave}')\n"
            f"       AND NOT EXISTS (SELECT 1 FROM dbo.perfil_permissoes WHERE id_perfil = '{perfil}' AND chave_permissao = '{chave}')\n"
            "        INSERT INTO dbo.perfil_permissoes (id_perfil, chave_permissao, permitido, criado_em, atualizado_em)\n"
            f"        VALUES ('{perfil}', '{chave}', 1, GETDATE(), GETDATE());\n"
            "END;"
        )
    return instrucoes


def ensure_chat_schema(cursor) -> None:
    for instrucao in schema_statements():
        cursor.execute(instrucao)


def render_migration_sql() -> str:
    cabecalho = (
        "-- Conecta - Chat interno, Etapa 1 (V072). Aditiva e idempotente: nao altera nem remove dados existentes.\n"
        "-- Gerada de rh_api/repositories/chat_schema.py (um teste garante que coincide com o bootstrap runtime).\n"
        "-- Tabelas chat_canais, chat_mensagens e chat_leitura (datas em UTC), canal Geral para cada Unidade ativa,\n"
        "-- permissoes chat.* e o valor inicial dos perfis, inseridos apenas quando faltam (nunca sobrescreve Perfis e Permissoes).\n\n"
    )
    return cabecalho + "\n\n".join(schema_statements()) + "\n"


def render_rollback_sql() -> str:
    linhas = [
        "-- Rollback da V072 (Chat interno). Recusa se houver mensagens; remove tabelas, permissoes chat.* e a funcao Chat.\n",
        (
            "IF OBJECT_ID('dbo.chat_mensagens', 'U') IS NOT NULL AND EXISTS (SELECT 1 FROM dbo.chat_mensagens)\n"
            "    THROW 50000, 'Existem mensagens no Chat: exporte/remova os dados manualmente antes do rollback.', 1;\n"
        ),
    ]
    for nome in ("chat_leitura", "chat_mensagens", "chat_canais"):
        linhas.append(f"IF OBJECT_ID('dbo.{nome}', 'U') IS NOT NULL DROP TABLE dbo.{nome};\n")
    linhas.append("IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL DELETE FROM dbo.perfil_permissoes WHERE chave_permissao LIKE 'chat.%';\n")
    linhas.append("IF OBJECT_ID('dbo.acesso_excecoes', 'U') IS NOT NULL DELETE FROM dbo.acesso_excecoes WHERE chave_permissao LIKE 'chat.%';\n")
    linhas.append("IF OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL DELETE FROM dbo.permissoes WHERE chave LIKE 'chat.%';\n")
    linhas.append("IF OBJECT_ID('dbo.modulos_funcoes', 'U') IS NOT NULL DELETE FROM dbo.modulos_funcoes WHERE funcao = 'chat';\n")
    linhas.append("IF OBJECT_ID('dbo.operacoes_modulos', 'U') IS NOT NULL DELETE FROM dbo.operacoes_modulos WHERE funcao = 'chat';\n")
    return "".join(linhas)

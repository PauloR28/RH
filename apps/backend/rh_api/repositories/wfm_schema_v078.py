"""Schema V078 do WFM: status de presença personalizados por operação + permissão para cadastrá-los.

Fonte ÚNICA do DDL: `ensure_wfm_v078(cursor)` roda no bootstrap (e na primeira necessidade, pelo repositório) e
`render_migration_sql()` gera `infra/sql/migrations/V078__wfm_status_presenca.sql` (um teste garante que coincidem).
Aditiva e idempotente: só cria a tabela, o índice e a permissão; não toca em `wfm_presencas` (histórico intacto).

  * wfm_presenca_status  status criados pela operação (`operacao` = chave da operação-base; as escalas dela herdam).
                         `codigo` é o que vai para wfm_presencas.status (até 20); `categoria` diz como entra no cálculo.
  * Permissão `wfm.presenca_status.editar` (Perfis e Permissões > Operação > WFM), valor inicial nos perfis que já
    administram os cadastros do WFM.
"""

from __future__ import annotations

from ..rbac import PERMISSOES_WFM_V078

_TABELA = (
    "IF OBJECT_ID('dbo.wfm_presenca_status', 'U') IS NULL\n"
    "BEGIN\n"
    "    CREATE TABLE dbo.wfm_presenca_status (\n"
    "        id_status INT IDENTITY(1,1) NOT NULL PRIMARY KEY,\n"
    "        operacao NVARCHAR(60) NOT NULL,\n"
    "        codigo NVARCHAR(20) NOT NULL,\n"
    "        sigla NVARCHAR(4) NOT NULL,\n"
    "        rotulo NVARCHAR(60) NOT NULL,\n"
    "        categoria NVARCHAR(20) NOT NULL,\n"
    "        ativo BIT NOT NULL CONSTRAINT DF_wfm_presenca_status_ativo DEFAULT 1,\n"
    "        criado_por NVARCHAR(180) NULL,\n"
    "        criado_em DATETIME NOT NULL CONSTRAINT DF_wfm_presenca_status_criado_em DEFAULT GETDATE(),\n"
    "        atualizado_em DATETIME NOT NULL CONSTRAINT DF_wfm_presenca_status_atualizado_em DEFAULT GETDATE(),\n"
    "        CONSTRAINT UQ_wfm_presenca_status UNIQUE (operacao, codigo)\n"
    "    );\n"
    "END;"
)
_INDICE = (
    "IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_wfm_presenca_status_sigla' AND object_id = OBJECT_ID('dbo.wfm_presenca_status'))\n"
    "BEGIN\n"
    "    CREATE INDEX IX_wfm_presenca_status_sigla ON dbo.wfm_presenca_status(operacao, sigla);\n"
    "END;"
)


def _texto_sql(valor: str) -> str:
    """Literal N'...' só com ASCII (acentos viram NCHAR), igual às migrations anteriores."""
    partes: list[str] = []
    atual = ""
    for ch in valor:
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


def _permissao_sql(chave: str, descricao: str, critica: bool, perfis: tuple[str, ...]) -> str:
    blocos = [
        "IF OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL\n"  # nosec B608 - só constantes do código
        "BEGIN\n"
        f"    IF NOT EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = '{chave}')\n"
        "        INSERT INTO dbo.permissoes (chave, modulo, descricao, critica, criado_em)\n"
        f"        VALUES ('{chave}', N'WFM', {_texto_sql(descricao)}, {1 if critica else 0}, GETDATE());\n"
        "END;",
        "IF COL_LENGTH('dbo.permissoes', 'modulo_dono') IS NOT NULL\n"  # nosec B608
        f"    EXEC(N'UPDATE dbo.permissoes SET modulo_dono = ''operacao'', abre_modulo = 0 WHERE chave = ''{chave}'' AND modulo_dono IS NULL;');",
    ]
    for perfil in perfis:
        blocos.append(
            "IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL AND OBJECT_ID('dbo.perfis', 'U') IS NOT NULL AND OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL\n"  # nosec B608
            "BEGIN\n"
            f"    IF EXISTS (SELECT 1 FROM dbo.perfis WHERE id_perfil = '{perfil}')\n"
            f"       AND EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = '{chave}')\n"
            f"       AND NOT EXISTS (SELECT 1 FROM dbo.perfil_permissoes WHERE id_perfil = '{perfil}' AND chave_permissao = '{chave}')\n"
            "        INSERT INTO dbo.perfil_permissoes (id_perfil, chave_permissao, permitido, criado_em, atualizado_em)\n"
            f"        VALUES ('{perfil}', '{chave}', 1, GETDATE(), GETDATE());\n"
            "END;"
        )
    return "\n\n".join(blocos)


def schema_statements() -> list[str]:
    return [_TABELA, _INDICE]


def ensure_wfm_v078(cursor) -> None:
    """Só o DDL (a permissão e os valores iniciais o bootstrap já sincroniza a partir do rbac.py)."""
    for instrucao in schema_statements():
        cursor.execute(instrucao)


def render_migration_sql() -> str:
    cabecalho = (
        "-- Conecta - WFM V078: status de presenca personalizados por operacao e permissao para cadastra-los.\n"
        "-- Aditiva e idempotente. Gerada de rh_api/repositories/wfm_schema_v078.py (um teste garante que coincide com o bootstrap).\n"
        "-- Nao altera dbo.wfm_presencas: os lancamentos ja feitos continuam como estao.\n\n"
    )
    permissoes = [_permissao_sql(*p) for p in PERMISSOES_WFM_V078]
    return cabecalho + "\n\n".join([*schema_statements(), *permissoes]) + "\n"


def render_rollback_sql() -> str:
    chaves = ", ".join(f"'{p[0]}'" for p in PERMISSOES_WFM_V078)
    return (
        "-- Rollback da V078. Remove a permissao e o cadastro de status personalizados.\n"  # nosec B608
        "-- ATENCAO: lancamentos em dbo.wfm_presencas com codigo personalizado continuam gravados, mas deixam de ter\n"
        "-- sigla/categoria (as telas mostram o codigo e as contas os ignoram). Exporte a tabela antes, se for o caso.\n"
        f"IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL DELETE FROM dbo.perfil_permissoes WHERE chave_permissao IN ({chaves});\n"
        f"IF OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL DELETE FROM dbo.permissoes WHERE chave IN ({chaves});\n"
        "IF OBJECT_ID('dbo.wfm_presenca_status', 'U') IS NOT NULL DROP TABLE dbo.wfm_presenca_status;\n"
    )

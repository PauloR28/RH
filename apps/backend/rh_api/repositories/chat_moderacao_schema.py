"""Moderação do Chat (V094, 13/dez/2026). Fonte ÚNICA do DDL: `ensure_chat_moderacao(cursor)` roda no bootstrap e
`render_migration_sql()` gera `infra/sql/migrations/V094__chat_moderacao.sql` (um teste garante que coincidem).
Aditiva e idempotente.

  * `chat_canais.fechado_em` / `fechado_por` — canal fechado: ninguém envia, todos continuam lendo.
  * `chat_mensagens.apagado_por` — quem excluiu a mensagem pela moderação (o texto fica guardado no banco).
  * permissões `chat.exportar` (exportar conversas) e `chat.moderar` (ver conversas, editar, excluir, fechar canal),
    ligadas só no Administrador, que recebe o catálogo inteiro.
"""

from __future__ import annotations

from ..modulos_catalogo import abre_modulo_padrao, modulo_dono_padrao
from .chat_schema import _nstr

CHAVES = ("chat.exportar", "chat.moderar")

_COLUNAS = (
    ("chat_canais", "fechado_em", "DATETIME2(0) NULL"),
    ("chat_canais", "fechado_por", "NVARCHAR(180) NULL"),
    ("chat_mensagens", "apagado_por", "NVARCHAR(180) NULL"),
)


def _coluna(tabela: str, coluna: str, tipo: str) -> str:
    return (
        f"IF OBJECT_ID('dbo.{tabela}', 'U') IS NOT NULL AND COL_LENGTH('dbo.{tabela}', '{coluna}') IS NULL\n"  # nosec B608 - valores fixos do código
        f"BEGIN\n    ALTER TABLE dbo.{tabela} ADD {coluna} {tipo};\nEND;"
    )


def schema_statements() -> list[str]:
    from ..rbac import PERMISSION_DEFINITIONS, ROLE_PERMISSIONS

    instrucoes = [_coluna(*c) for c in _COLUNAS]
    for chave in CHAVES:
        d = PERMISSION_DEFINITIONS[chave]
        instrucoes.append(
            "IF OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL\n"  # nosec B608 - só valores fixos do código (chaves, perfis e textos internos)
            "BEGIN\n"
            f"    IF NOT EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = '{chave}')\n"
            "        INSERT INTO dbo.permissoes (chave, modulo, descricao, critica, criado_em)\n"
            f"        VALUES ('{chave}', {_nstr(d.module)}, {_nstr(d.description)}, {1 if d.critical else 0}, GETDATE());\n"
            "END;"
        )
        instrucoes.append(
            "IF COL_LENGTH('dbo.permissoes', 'modulo_dono') IS NOT NULL\n"  # nosec B608 - só valores fixos do código (chaves, perfis e textos internos)
            f"    EXEC(N'UPDATE dbo.permissoes SET modulo_dono = ''{modulo_dono_padrao(chave, d.module)}'', "
            f"abre_modulo = {1 if abre_modulo_padrao(chave) else 0} WHERE chave = ''{chave}'' AND modulo_dono IS NULL;');"
        )
    for perfil, chaves in sorted(ROLE_PERMISSIONS.items()):
        for chave in sorted(set(chaves) & set(CHAVES)):
            instrucoes.append(
                "IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL AND OBJECT_ID('dbo.perfis', 'U') IS NOT NULL AND OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL\n"  # nosec B608 - só valores fixos do código (chaves, perfis e textos internos)
                "BEGIN\n"
                f"    IF EXISTS (SELECT 1 FROM dbo.perfis WHERE id_perfil = '{perfil}')\n"
                f"       AND EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = '{chave}')\n"
                f"       AND NOT EXISTS (SELECT 1 FROM dbo.perfil_permissoes WHERE id_perfil = '{perfil}' AND chave_permissao = '{chave}')\n"
                "        INSERT INTO dbo.perfil_permissoes (id_perfil, chave_permissao, permitido, criado_em, atualizado_em)\n"
                f"        VALUES ('{perfil}', '{chave}', 1, GETDATE(), GETDATE());\n"
                "END;"
            )
    return instrucoes


def ensure_chat_moderacao(cursor) -> None:
    for instrucao in schema_statements():
        cursor.execute(instrucao)


def render_migration_sql() -> str:
    cabecalho = (
        "-- Conecta - Chat: moderacao (V094). Aditiva e idempotente: nao altera nem remove dados existentes.\n"
        "-- Gerada de rh_api/repositories/chat_moderacao_schema.py (um teste garante que coincide com o bootstrap runtime).\n"
        "-- Colunas chat_canais.fechado_em/fechado_por e chat_mensagens.apagado_por; permissoes chat.exportar e chat.moderar.\n\n"
    )
    return cabecalho + "\n\n".join(schema_statements()) + "\n"


def render_rollback_sql() -> str:
    lista = ", ".join(f"'{c}'" for c in CHAVES)
    return (
        "-- Rollback da V094 (Chat: moderacao). Canais e mensagens ficam; perde-se o registro de canal fechado e de quem excluiu.\n"  # nosec B608 - só valores fixos do código (chaves, perfis e textos internos)
        f"IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL DELETE FROM dbo.perfil_permissoes WHERE chave_permissao IN ({lista});\n"
        f"IF OBJECT_ID('dbo.acesso_excecoes', 'U') IS NOT NULL DELETE FROM dbo.acesso_excecoes WHERE chave_permissao IN ({lista});\n"
        f"IF OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL DELETE FROM dbo.permissoes WHERE chave IN ({lista});\n"
        "IF COL_LENGTH('dbo.chat_mensagens', 'apagado_por') IS NOT NULL ALTER TABLE dbo.chat_mensagens DROP COLUMN apagado_por;\n"
        "IF COL_LENGTH('dbo.chat_canais', 'fechado_por') IS NOT NULL ALTER TABLE dbo.chat_canais DROP COLUMN fechado_por;\n"
        "IF COL_LENGTH('dbo.chat_canais', 'fechado_em') IS NOT NULL ALTER TABLE dbo.chat_canais DROP COLUMN fechado_em;\n"
    )

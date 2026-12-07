"""Canais do Chat pela liderança (V089, 07/dez/2026). Fonte ÚNICA do DDL: `ensure_chat_canais_proprios(cursor)` roda no
bootstrap e `render_migration_sql()` gera `infra/sql/migrations/V089__chat_canais_proprios.sql` (um teste garante que
coincidem). Aditiva e idempotente.

  * `chat_canais.criado_por_id` — dono do canal (o login em `criado_por` pode mudar). Canais anteriores ficam sem dono e
    continuam só com quem administra o Chat.
  * permissões `chat.canais.criar` e `chat.canais.proprios`, ligadas no padrão dos perfis de liderança e do Administrador.
"""

from __future__ import annotations

from ..modulos_catalogo import abre_modulo_padrao, modulo_dono_padrao
from .chat_schema import _nstr

CHAVES = ("chat.canais.criar", "chat.canais.proprios")

_COLUNA = (
    "IF OBJECT_ID('dbo.chat_canais', 'U') IS NOT NULL AND COL_LENGTH('dbo.chat_canais', 'criado_por_id') IS NULL\n"
    "BEGIN\n    ALTER TABLE dbo.chat_canais ADD criado_por_id INT NULL;\nEND;"
)


def schema_statements() -> list[str]:
    from ..rbac import PERMISSION_DEFINITIONS, ROLE_PERMISSIONS

    instrucoes = [_COLUNA]
    # Só insere o que falta; nunca sobrescreve o que o admin marcou em Perfis e Permissões.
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


def ensure_chat_canais_proprios(cursor) -> None:
    for instrucao in schema_statements():
        cursor.execute(instrucao)


def render_migration_sql() -> str:
    cabecalho = (
        "-- Conecta - Chat: canais pela lideranca (V089). Aditiva e idempotente: nao altera nem remove dados existentes.\n"
        "-- Gerada de rh_api/repositories/chat_canais_proprios_schema.py (um teste garante que coincide com o bootstrap runtime).\n"
        "-- Coluna chat_canais.criado_por_id e permissoes chat.canais.criar / chat.canais.proprios, inseridas so quando faltam.\n\n"
    )
    return cabecalho + "\n\n".join(schema_statements()) + "\n"


def render_rollback_sql() -> str:
    lista = ", ".join(f"'{c}'" for c in CHAVES)
    return (
        "-- Rollback da V089 (Chat: canais pela lideranca). Os canais e mensagens ficam; perde-se apenas o registro de quem criou.\n"  # nosec B608 - só valores fixos do código (chaves, perfis e textos internos)
        f"IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL DELETE FROM dbo.perfil_permissoes WHERE chave_permissao IN ({lista});\n"
        f"IF OBJECT_ID('dbo.acesso_excecoes', 'U') IS NOT NULL DELETE FROM dbo.acesso_excecoes WHERE chave_permissao IN ({lista});\n"
        f"IF OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL DELETE FROM dbo.permissoes WHERE chave IN ({lista});\n"
        "IF COL_LENGTH('dbo.chat_canais', 'criado_por_id') IS NOT NULL ALTER TABLE dbo.chat_canais DROP COLUMN criado_por_id;\n"
    )

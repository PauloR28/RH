"""Permissões próprias de Treinamentos (V090, 07/dez/2026). Gera `infra/sql/migrations/V090__treinamentos_permissoes.sql` (um
teste garante que coincidem). Aditiva e idempotente: só insere o que falta, nunca sobrescreve Perfis e Permissões. No DEV e
na produção a semente do bootstrap já insere as mesmas linhas ao subir o backend.
"""

from __future__ import annotations

from ..modulos_catalogo import abre_modulo_padrao, modulo_dono_padrao
from .chat_schema import _nstr


def schema_statements() -> list[str]:
    from ..rbac import CHAVES_TREINAMENTOS_V090, PERMISSION_DEFINITIONS, PERMISSOES_TREINAMENTOS_V090

    instrucoes = []
    for chave in CHAVES_TREINAMENTOS_V090:
        d = PERMISSION_DEFINITIONS[chave]
        instrucoes.append(
            "IF OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL\n"  # nosec B608 - só valores fixos do código
            "BEGIN\n"
            f"    IF NOT EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = '{chave}')\n"
            "        INSERT INTO dbo.permissoes (chave, modulo, descricao, critica, criado_em)\n"
            f"        VALUES ('{chave}', {_nstr(d.module)}, {_nstr(d.description)}, {1 if d.critical else 0}, GETDATE());\n"
            "END;"
        )
        instrucoes.append(
            "IF COL_LENGTH('dbo.permissoes', 'modulo_dono') IS NOT NULL\n"  # nosec B608 - só valores fixos do código
            f"    EXEC(N'UPDATE dbo.permissoes SET modulo_dono = ''{modulo_dono_padrao(chave, d.module)}'', "
            f"abre_modulo = {1 if abre_modulo_padrao(chave) else 0} WHERE chave = ''{chave}'' AND modulo_dono IS NULL;');"
        )
    for perfil, chaves in PERMISSOES_TREINAMENTOS_V090:
        for chave in chaves:
            instrucoes.append(
                "IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL AND OBJECT_ID('dbo.perfis', 'U') IS NOT NULL AND OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL\n"  # nosec B608 - só valores fixos do código
                "BEGIN\n"
                f"    IF EXISTS (SELECT 1 FROM dbo.perfis WHERE id_perfil = '{perfil}')\n"
                f"       AND EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = '{chave}')\n"
                f"       AND NOT EXISTS (SELECT 1 FROM dbo.perfil_permissoes WHERE id_perfil = '{perfil}' AND chave_permissao = '{chave}')\n"
                "        INSERT INTO dbo.perfil_permissoes (id_perfil, chave_permissao, permitido, criado_em, atualizado_em)\n"
                f"        VALUES ('{perfil}', '{chave}', 1, GETDATE(), GETDATE());\n"
                "END;"
            )
    return instrucoes + equivalencia_statements()


def equivalencia_statements() -> list[str]:
    """Quem TEM no banco a chave antiga recebe a nova (inclui perfis criados pela tela). Só insere linha que falta: chave
    desmarcada depois fica gravada como não permitida e nunca é recolocada. Usada pela migration e pelo bootstrap."""
    from ..rbac import EQUIVALENCIAS_TREINAMENTOS_V090, PERFIS_SEM_EQUIVALENCIA_V090

    fora = ", ".join(f"'{p}'" for p in PERFIS_SEM_EQUIVALENCIA_V090)
    return [
        "IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL\n"  # nosec B608 - só valores fixos do código
        "    INSERT INTO dbo.perfil_permissoes (id_perfil, chave_permissao, permitido, criado_em, atualizado_em)\n"
        f"    SELECT pp.id_perfil, '{nova}', 1, GETDATE(), GETDATE() FROM dbo.perfil_permissoes pp\n"
        f"    WHERE pp.chave_permissao = '{base}' AND pp.permitido = 1 AND pp.id_perfil NOT IN ({fora})\n"
        f"      AND EXISTS (SELECT 1 FROM dbo.permissoes WHERE chave = '{nova}')\n"
        f"      AND NOT EXISTS (SELECT 1 FROM dbo.perfil_permissoes e WHERE e.id_perfil = pp.id_perfil AND e.chave_permissao = '{nova}');"
        for base, novas in EQUIVALENCIAS_TREINAMENTOS_V090
        for nova in novas
    ]


def render_migration_sql() -> str:
    cabecalho = (
        "-- Conecta - Treinamentos: permissoes proprias (V090). Aditiva e idempotente: nao altera nem remove dados existentes.\n"
        "-- Gerada de rh_api/repositories/treinamentos_permissoes_schema.py (um teste garante que coincidem).\n\n"
    )
    return cabecalho + "\n\n".join(schema_statements()) + "\n"


def render_rollback_sql() -> str:
    from ..rbac import CHAVES_TREINAMENTOS_V090

    lista = ", ".join(f"'{c}'" for c in CHAVES_TREINAMENTOS_V090)
    return (
        "-- Rollback da V090. Remove so as chaves treinamentos.*; o autoatendimento (onboarding.*) da Qualidade fica.\n"  # nosec B608 - só valores fixos do código
        f"IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL DELETE FROM dbo.perfil_permissoes WHERE chave_permissao IN ({lista});\n"
        f"IF OBJECT_ID('dbo.acesso_excecoes', 'U') IS NOT NULL DELETE FROM dbo.acesso_excecoes WHERE chave_permissao IN ({lista});\n"
        f"IF OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL DELETE FROM dbo.permissoes WHERE chave IN ({lista});\n"
    )

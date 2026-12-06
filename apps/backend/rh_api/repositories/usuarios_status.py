"""Situação do usuário (Ativo / Inativo / Bloqueado / Excluido) — fonte única (exclusão lógica, 05/dez/2026).

Excluir um usuário deixou de apagar a linha: o status vira 'Excluido' (com `excluido_em`/`excluido_por`), o histórico
(Monitoria, WFM, auditoria) continua apontando para ele e o admin pode reativá-lo. Login e e-mail seguem ocupados.

  * `SQL_USUARIO_ATIVO`       filtro das listas para escolher/atribuir pessoas (padrão de `SQL_MONITORIA_NAO_EXCLUIDA`).
  * `SQL_USUARIO_NAO_EXCLUIDO` telas que já mostram Inativo/Bloqueado de propósito: só some o excluído.
  * `situacao` / `nome_com_situacao`  marca "(inativo)"/"(excluído)" em históricos.

Os filtros supõem o alias `u` para `dbo.usuarios`.

DDL: `ensure_usuarios_exclusao_schema(cursor)` roda antes da exclusão e `render_migration_sql()` gera
`infra/sql/migrations/V080__usuarios_exclusao_logica.sql` (um teste garante que coincidem). Aditiva e idempotente.
"""

from __future__ import annotations

STATUS_ATIVO = "Ativo"
STATUS_INATIVO = "Inativo"
STATUS_BLOQUEADO = "Bloqueado"
STATUS_EXCLUIDO = "Excluido"

SQL_USUARIO_ATIVO = "ISNULL(u.status, 'Ativo') = 'Ativo'"
SQL_USUARIO_NAO_EXCLUIDO = "ISNULL(u.status, 'Ativo') <> 'Excluido'"

_ROTULOS = {"inativo": "inativo", "bloqueado": "bloqueado", "excluido": "excluído"}


def situacao(status: str | None) -> str:
    """'ativo' | 'inativo' | 'bloqueado' | 'excluido' (vazio/desconhecido = ativo, como `ISNULL(status, 'Ativo')`)."""
    valor = str(status or "").strip().lower().replace("í", "i")
    return valor if valor in _ROTULOS else "ativo"


def eh_excluido(status: str | None) -> bool:
    return situacao(status) == "excluido"


def nome_com_situacao(nome: str, status: str | None) -> str:
    """"Fulano (inativo)" / "Fulano (excluído)" para históricos; ativo fica como está."""
    rotulo = _ROTULOS.get(situacao(status))
    return f"{nome} ({rotulo})" if rotulo else nome


_COLUNAS = (
    ("excluido_em", "DATETIME NULL"),
    ("excluido_por", "NVARCHAR(180) NULL"),
)

_garantido = False


def schema_statements() -> list[str]:
    return [
        (
            f"IF OBJECT_ID('dbo.usuarios', 'U') IS NOT NULL AND COL_LENGTH('dbo.usuarios', '{nome}') IS NULL\n"
            f"BEGIN\n    ALTER TABLE dbo.usuarios ADD {nome} {tipo};\nEND;"
        )
        for nome, tipo in _COLUNAS
    ]


def ensure_usuarios_exclusao_schema(cursor, *, forcar: bool = False) -> None:
    """Idempotente. Depois da 1ª vez no processo, só roda de novo com `forcar`."""
    global _garantido
    if _garantido and not forcar:
        return
    for instrucao in schema_statements():
        cursor.execute(instrucao)
    _garantido = True


def render_migration_sql() -> str:
    cabecalho = (
        "-- Conecta - V080: exclusao logica de usuario (status 'Excluido' + excluido_em / excluido_por).\n"
        "-- Aditiva e idempotente. Gerada de rh_api/repositories/usuarios_status.py (um teste garante que coincide).\n"
        "-- Nao altera dados: usuarios existentes continuam com o status que tem.\n\n"
    )
    return cabecalho + "\n\n".join(schema_statements()) + "\n"


def render_rollback_sql() -> str:
    cabecalho = (
        "-- Rollback da V080. Remove excluido_em / excluido_por.\n"
        "-- ATENCAO: usuarios com status 'Excluido' continuam assim (sem data/autor da exclusao). Para voltar ao\n"
        "-- comportamento anterior, reative-os ou troque o status para 'Inativo' ANTES de reverter o codigo.\n\n"
    )
    instrucoes = [
        f"IF OBJECT_ID('dbo.usuarios', 'U') IS NOT NULL AND COL_LENGTH('dbo.usuarios', '{nome}') IS NOT NULL\n"
        f"    ALTER TABLE dbo.usuarios DROP COLUMN {nome};"
        for nome, _tipo in _COLUNAS
    ]
    return cabecalho + "\n".join(instrucoes) + "\n"

"""Desligamento (Turnover) do operador — V081 (06/dez/2026).

`dbo.usuarios_desligamento` guarda o evento IRREVERSÍVEL "Registrar Turnover": quem, a partir de que data (X), por quem e com que
confirmação. Uma linha por usuário (UNIQUE). Não há tela nem rota para desfazer; readmissão = novo cadastro.

Efeitos (feitos por `repositories/wfm_turnover.py`):
  * lança TO manual em wfm_presencas em X: o TO HERDADO vale de X em diante (meses seguintes);
  * X <= hoje: o perfil é desativado na hora; X futura: evento pendente (`aplicado_em` NULL) e o perfil é desativado em X por
    mecanismo LAZY, sem scheduler: `aplicar_vencidos` roda a cada recarga do cache de acessos (TTL curto) e em todo login/sessão;
  * o acesso cai em X mesmo que o lazy ainda não tenha rodado: o cache de acessos e os logins também tratam
    `data_desligamento <= hoje` como "sem acesso" (`usuario_sem_acesso`);
  * Inativo/Ativo não pode mais ser revertido (`exigir_sem_desligamento`, 409 "Desligado por Turnover").

DDL: `ensure_usuarios_desligamento_schema(cursor)` (runtime/bootstrap) e `render_migration_sql()` gera
`infra/sql/migrations/V081__usuarios_desligamento.sql` (um teste garante que coincidem). Aditiva e idempotente.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date

from fastapi import HTTPException, status

MENSAGEM_DESLIGADO = "Desligado por Turnover: o perfil não pode ser reativado. Para readmitir, faça um novo cadastro."

_TABELA = (
    "IF OBJECT_ID('dbo.usuarios_desligamento', 'U') IS NULL\n"
    "BEGIN\n"
    "    CREATE TABLE dbo.usuarios_desligamento (\n"
    "        id INT IDENTITY(1,1) NOT NULL PRIMARY KEY,\n"
    "        id_usuario INT NOT NULL,\n"
    "        operacao_base NVARCHAR(60) NOT NULL,\n"
    "        data_desligamento DATE NOT NULL,\n"
    "        registrado_por NVARCHAR(180) NOT NULL,\n"
    "        registrado_em DATETIME NOT NULL CONSTRAINT DF_usuarios_desligamento_registrado_em DEFAULT GETDATE(),\n"
    "        confirmado_por NVARCHAR(180) NOT NULL,\n"
    "        motivo NVARCHAR(300) NULL,\n"
    "        aplicado_em DATETIME NULL,\n"
    "        CONSTRAINT UQ_usuarios_desligamento_usuario UNIQUE (id_usuario)\n"
    "    );\n"
    "END;"
)
_INDICE = (
    "IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_usuarios_desligamento_operacao' AND object_id = OBJECT_ID('dbo.usuarios_desligamento'))\n"
    "BEGIN\n"
    "    CREATE INDEX IX_usuarios_desligamento_operacao ON dbo.usuarios_desligamento(operacao_base, data_desligamento);\n"
    "END;"
)

_garantido = False


def schema_statements() -> list[str]:
    return [_TABELA, _INDICE]


def ensure_usuarios_desligamento_schema(cursor, *, forcar: bool = False) -> None:
    """Idempotente. Depois da 1ª vez no processo, só roda de novo com `forcar`."""
    global _garantido
    if _garantido and not forcar:
        return
    for instrucao in schema_statements():
        cursor.execute(instrucao)
    _garantido = True


def render_migration_sql() -> str:
    from ..rbac import PERMISSOES_WFM_V081
    from .wfm_schema_v078 import _permissao_sql

    cabecalho = (
        "-- Conecta - V081: desligamento (Turnover) irreversivel do operador (dbo.usuarios_desligamento) e permissao wfm.turnover.registrar.\n"
        "-- Aditiva e idempotente. Gerada de rh_api/repositories/usuarios_desligamento.py (um teste garante que coincide).\n"
        "-- Nao altera dados existentes.\n\n"
    )
    permissoes = [_permissao_sql(*p) for p in PERMISSOES_WFM_V081]
    return cabecalho + "\n\n".join([*schema_statements(), *permissoes]) + "\n"


def render_rollback_sql() -> str:
    from ..rbac import PERMISSOES_WFM_V081

    chaves = ", ".join(f"'{p[0]}'" for p in PERMISSOES_WFM_V081)
    return (
        "-- Rollback da V081. Remove a permissao e a tabela de desligamentos.\n"  # nosec B608
        "-- ATENCAO: perde-se o registro dos desligamentos (quem/quando/confirmacao). Os TO lancados em dbo.wfm_presencas e os\n"
        "-- perfis ja desativados continuam como estao; a trava de reativacao deixa de existir. Exporte a tabela antes, se for o caso.\n"
        f"IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL DELETE FROM dbo.perfil_permissoes WHERE chave_permissao IN ({chaves});\n"
        f"IF OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL DELETE FROM dbo.permissoes WHERE chave IN ({chaves});\n"
        "IF OBJECT_ID('dbo.usuarios_desligamento', 'U') IS NOT NULL DROP TABLE dbo.usuarios_desligamento;\n"
    )


# ------------------------------------------------------------------ confirmação pelo nome
def _normalizar_nome(texto: str) -> str:
    sem = "".join(c for c in unicodedata.normalize("NFKD", str(texto or "")) if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", sem).strip().lower()


def nome_confere(digitado: str, nome_operador: str) -> bool:
    """Confirmação do desligamento: o nome digitado confere com o do operador (sem diferença de caixa, acento ou espaços)."""
    a = _normalizar_nome(digitado)
    return bool(a) and a == _normalizar_nome(nome_operador)


# ------------------------------------------------------------------ leitura (tolerante à tabela ausente)
def tabela_existe(cursor) -> bool:
    try:
        cursor.execute("SELECT OBJECT_ID('dbo.usuarios_desligamento', 'U')")
        row = cursor.fetchone()
        return bool(row and row[0] is not None)
    except Exception:  # noqa: BLE001 - sem banco/permissão: trata como ausente
        return False


def desligamento_do_usuario(cursor, id_usuario: int) -> dict | None:
    """Evento do usuário ({data, registrado_por, aplicado_em}) ou None (inclui tabela ausente)."""
    if not tabela_existe(cursor):
        return None
    cursor.execute(
        "SELECT data_desligamento, registrado_por, aplicado_em FROM dbo.usuarios_desligamento WHERE id_usuario = ?",
        (int(id_usuario),),
    )
    row = cursor.fetchone()
    if not row:
        return None
    return {"data": row[0], "registrado_por": row[1], "aplicado_em": row[2]}


def exigir_sem_desligamento(cursor, id_usuario: int) -> None:
    """Trava de reativação (irreversível): 409 se o usuário tem desligamento registrado."""
    if desligamento_do_usuario(cursor, id_usuario):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=MENSAGEM_DESLIGADO)


def desligamentos_da_operacao(cursor, operacao_base: str, ate: date, ids=None) -> dict[int, date]:
    """id_usuario -> X dos desligamentos da operação-base com X <= `ate` (falha/ausência = nenhum; não inventa desligamento)."""
    try:  # uma consulta só (sem checar a tabela antes): V081 ausente = erro de SQL = nenhum desligamento
        ids = [int(i) for i in (ids or [])]
        filtro = f" AND id_usuario IN ({','.join('?' for _ in ids)})" if ids else ""
        cursor.execute(
            "SELECT id_usuario, data_desligamento FROM dbo.usuarios_desligamento "  # nosec B608 - só marcadores "?"
            f"WHERE operacao_base = ? AND data_desligamento <= ?{filtro}",
            (operacao_base, ate, *ids),
        )
        return {int(r[0]): r[1] for r in cursor.fetchall()}
    except Exception:  # noqa: BLE001
        return {}


# ------------------------------------------------------------------ mecanismo lazy
_SQL_DESATIVAR_VENCIDOS = (
    "UPDATE u SET status = 'Inativo', desativado_em = GETDATE(), atualizado_por = N'Turnover (automatico)', atualizado_em = GETDATE() "
    "FROM dbo.usuarios u JOIN dbo.usuarios_desligamento d ON d.id_usuario = u.id_usuario "
    "WHERE d.aplicado_em IS NULL AND d.data_desligamento <= CAST(GETDATE() AS DATE) AND ISNULL(u.status, 'Ativo') = 'Ativo'"
)
_SQL_MARCAR_APLICADOS = (
    "UPDATE dbo.usuarios_desligamento SET aplicado_em = GETDATE() "
    "WHERE aplicado_em IS NULL AND data_desligamento <= CAST(GETDATE() AS DATE)"
)


def aplicar_vencidos(cursor) -> None:
    """Desativa o perfil de quem tem desligamento com X <= hoje e ainda não foi aplicado (idempotente, tabela minúscula).
    Chamado a cada recarga do cache de acessos e nos logins; NÃO é scheduler. A caller decide commit (autocommit no cache)."""
    if not tabela_existe(cursor):
        return
    cursor.execute(_SQL_DESATIVAR_VENCIDOS)
    cursor.execute(_SQL_MARCAR_APLICADOS)


def usuario_sem_acesso(cursor, user_row: dict) -> bool:
    """Substitui `status != ativo` nos logins/sessão: também barra quem tem desligamento vencido, mesmo que o lazy não tenha
    rodado ainda. Aplica os vencidos (idempotente) antes de decidir."""
    if str(user_row.get("status") or "").strip().lower() != "ativo":
        return True
    try:
        if not tabela_existe(cursor):
            return False
        aplicar_vencidos(cursor)
        cursor.execute(
            "SELECT TOP 1 1 FROM dbo.usuarios_desligamento WHERE id_usuario = ? AND data_desligamento <= CAST(GETDATE() AS DATE)",
            (int(user_row.get("id_usuario") or 0),),
        )
        vencido = cursor.fetchone() is not None
        if vencido:
            cursor.connection.commit()
        return vencido
    except Exception:  # noqa: BLE001 - não derruba o login por falha de leitura (o cache de acessos também barra)
        return False

"""Schema V088: verificação em duas etapas (MFA/TOTP).

Fonte ÚNICA do DDL: `ensure_mfa_schema(cursor)` roda no bootstrap e antes das operações de MFA, e `render_migration_sql()`
gera `infra/sql/migrations/V088__mfa.sql` (um teste garante que coincidem). Aditiva e idempotente.

  * usuarios.mfa_secret_pendente_encrypted  segredo novo, só vira o ativo depois de confirmado por um código.
  * usuarios.mfa_exigencia                  decisão do TI: NULL = padrão do perfil, 'exigido' ou 'dispensado'.
  * usuarios.mfa_ultimo_passo               último passo TOTP aceito (o mesmo código não vale duas vezes).
  * usuarios.mfa_falhas / mfa_bloqueado_ate erros seguidos e bloqueio temporário.
  * usuarios.mfa_redefinido_em              última vez que o TI zerou ou dispensou.
  * usuarios_mfa_recuperacao                códigos de recuperação: só o HMAC, uso único.
"""

from __future__ import annotations

_COLUNAS = (
    ("mfa_enabled", "BIT NULL"),
    ("mfa_secret_encrypted", "NVARCHAR(1000) NULL"),
    ("mfa_secret_pendente_encrypted", "NVARCHAR(1000) NULL"),
    ("mfa_exigencia", "NVARCHAR(12) NULL"),
    ("mfa_ultimo_passo", "BIGINT NULL"),
    ("mfa_falhas", "INT NULL"),
    ("mfa_bloqueado_ate", "DATETIME NULL"),
    ("mfa_redefinido_em", "DATETIME NULL"),
)

_TABELA = (
    "IF OBJECT_ID('dbo.usuarios_mfa_recuperacao', 'U') IS NULL\n"
    "BEGIN\n"
    "    CREATE TABLE dbo.usuarios_mfa_recuperacao (\n"
    "        id INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_usuarios_mfa_recuperacao PRIMARY KEY,\n"
    "        id_usuario INT NOT NULL,\n"
    "        codigo_hash NVARCHAR(64) NOT NULL,\n"
    "        usado_em DATETIME NULL,\n"
    "        criado_em DATETIME NOT NULL CONSTRAINT DF_usuarios_mfa_recuperacao_criado_em DEFAULT GETDATE()\n"
    "    );\n"
    "END;"
)

_INDICE = (
    "IF OBJECT_ID('dbo.usuarios_mfa_recuperacao', 'U') IS NOT NULL AND NOT EXISTS (\n"
    "    SELECT 1 FROM sys.indexes WHERE name = 'IX_usuarios_mfa_recuperacao_usuario' "
    "AND object_id = OBJECT_ID('dbo.usuarios_mfa_recuperacao'))\n"
    "    CREATE INDEX IX_usuarios_mfa_recuperacao_usuario ON dbo.usuarios_mfa_recuperacao (id_usuario, codigo_hash);"
)


def schema_statements() -> list[str]:
    colunas = [
        f"IF OBJECT_ID('dbo.usuarios', 'U') IS NOT NULL AND COL_LENGTH('dbo.usuarios', '{nome}') IS NULL\n"
        f"    ALTER TABLE dbo.usuarios ADD {nome} {tipo};"
        for nome, tipo in _COLUNAS
    ]
    return [*colunas, _TABELA, _INDICE]


def ensure_mfa_schema(cursor) -> None:
    for instrucao in schema_statements():
        cursor.execute(instrucao)


def render_migration_sql() -> str:
    cabecalho = (
        "-- Conecta - V088: verificacao em duas etapas (MFA).\n"
        "-- Aditiva e idempotente. Gerada de rh_api/repositories/mfa_schema.py (um teste garante que coincide).\n"
        "-- Nao altera dados existentes.\n\n"
    )
    return cabecalho + "\n\n".join(schema_statements()) + "\n"

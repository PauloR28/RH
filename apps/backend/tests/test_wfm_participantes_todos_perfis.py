"""V098: escala com participantes de todos os perfis (opcional por escala; padrão = só operadores)."""
from pathlib import Path

from rh_api.repositories.wfm import WfmRepositoryMixin
from rh_api.repositories.wfm_schema_v098 import render_migration_sql, render_rollback_sql, schema_statements

MIGRATIONS = Path(__file__).resolve().parents[3] / "infra" / "sql" / "migrations"


class _Cursor:
    def __init__(self, flag):
        self.flag, self.last = flag, ""
        self.connection = self

    def commit(self):
        pass

    def execute(self, sql, params=()):
        self.last = sql

    def fetchone(self):
        return (1,) if "COL_LENGTH" in self.last else ((self.flag,) if self.flag is not None else None)


class _Repo(WfmRepositoryMixin):
    pass


def test_migration_gerada_do_mesmo_ddl():
    assert (MIGRATIONS / "V098__wfm_participantes_todos_perfis.sql").read_text(encoding="utf-8") == render_migration_sql()
    assert (MIGRATIONS / "V098__wfm_participantes_todos_perfis.rollback.sql").read_text(encoding="utf-8") == render_rollback_sql()
    assert "COL_LENGTH" in schema_statements()[0]


def test_padrao_continua_so_operadores():
    filtro, params = _Repo()._wfm_participantes_sql("TI", _Cursor(0))
    assert "perfil_id IN" in filtro and params[0] == "TI" and len(params) > 1
    assert "perfil_id IN" in _Repo()._wfm_participantes_sql("TI")[0]  # sem cursor: regra de antes


def test_todos_perfis_nao_filtra_perfil_mas_mantem_vinculo_a_operacao():
    filtro, params = _Repo()._wfm_participantes_sql("TI::PLANTAO", _Cursor(1))
    assert filtro == "1 = 1" and params == ("TI",)

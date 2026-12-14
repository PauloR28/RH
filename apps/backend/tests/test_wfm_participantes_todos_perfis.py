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


def test_escala_do_time_de_ti_nao_exige_pausas():
    from rh_api.repositories.wfm_escala import _contrato_de_linha

    linha = {"codigo": "TI", "jornada_diaria_max_min": 480, "interjornada_min_min": 660, "max_dias_consecutivos": 6,
             "exigencias_pausa_json": '[{"a_partir_de_min": 240, "tipo": "DESCANSO", "quantidade": 1, "duracao_min": 15}]'}
    assert len(_contrato_de_linha(linha).exigencias_pausa) == 1  # operação comum: continua exigindo
    assert _contrato_de_linha(linha, True).exigencias_pausa == ()  # escala do time de TI: sem pausa obrigatória


def _aprovar(perfil, operacao):
    from rh_api.services import wfm_scope

    return wfm_scope.pode_aprovar_escala(perfil=perfil, id_usuario=7, operacoes_usuario=["TI", "OP1"], operacao=operacao, id_enviou=7, ids_na_escala=[7])[0]


def test_admin_aprova_propria_escala_so_nas_escalas_do_ti():
    assert _aprovar("administrador", "TI::PLANTAO") is True
    assert _aprovar("administrador", "OP1") is False  # operação comum: regra de antes
    assert _aprovar("supervisor", "TI::PLANTAO") is False  # outros perfis não mudam


def test_admin_edita_a_propria_escala_so_nas_escalas_do_ti():
    from rh_api.services import wfm_scope

    def edita(perfil, operacao):
        return wfm_scope.pode_editar_escala_de(perfil=perfil, id_usuario=7, operacoes_usuario=["TI", "OP1"], operacao=operacao, id_operador=7)

    assert edita("administrador", "TI::PADRAO") is True
    assert edita("administrador", "OP1") is False  # operação comum: conflito de interesse como antes
    assert edita("supervisor", "TI::PADRAO") is False  # outros perfis não mudam

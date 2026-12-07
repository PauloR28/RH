"""WFM — escala excluída (01/12/2026): histórico continua consultável nos relatórios, janela de 15 dias e restaurar (V079).

Roda sempre (inclusive com RH_ENVIRONMENT=ci): banco falso, sem conexão real e sem migration aplicada."""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

import pytest
from fastapi import HTTPException

from rh_api.auth import AuthenticatedUser
from rh_api.rbac import (
    PERMISSION_DEFINITIONS,
    ROLE_ADMIN,
    ROLE_ANALISTA_TI,
    ROLE_MANAGER,
    ROLE_SUPERVISOR,
    get_role_permissions,
)
from rh_api.repositories.wfm import WfmRepositoryMixin
from rh_api.repositories.wfm_gestao import JANELA_RESTAURAR_DIAS, WfmGestaoRepositoryMixin, _situacao_restauro
from rh_api.repositories.wfm_relatorios import WfmRelatoriosRepositoryMixin
from rh_api.repositories.wfm_schema import (
    render_migration_exclusao_escala_sql,
    render_rollback_exclusao_escala_sql,
    schema_exclusao_escala_statements,
)

CHAVE = "TI::PLANTAO"
AGORA = datetime(2026, 12, 1, 12, 0, 0)
RESTAURAR = "wfm.escala.restaurar"
MIGRATIONS = Path(__file__).resolve().parents[3] / "infra" / "sql" / "migrations"


def _user(perfil, operacoes=("TI",), extra=(), sem=()):
    permissoes = (set(get_role_permissions(perfil)) | set(extra)) - set(sem)
    return AuthenticatedUser(username=f"u_{perfil}", id_usuario=77, nome="Teste", perfil=perfil, operacoes=frozenset(operacoes), permissions=frozenset(permissoes))


# ---------------------------------------------------------------- banco falso
class _Cursor:
    def __init__(self, repo):
        self.repo = repo
        self.row = None
        self.rows: list = []
        self.connection = self
        self.rowcount = 1

    def commit(self):
        pass

    def execute(self, sql, params=()):
        r = self.repo
        r.sqls.append((sql, tuple(params)))
        self.row, self.rows = None, []
        self.rowcount = 0 if (r.linhas_afetadas == 0 and sql.startswith("UPDATE dbo.wfm_operacao_config")) else 1
        if sql == "SELECT GETDATE()":
            self.row = (r.relogio_sql,)
        elif "COL_LENGTH" in sql and sql.startswith("SELECT"):
            self.row = (1, 1)
        elif sql.startswith("SELECT excluida, excluida_em, atualizado_em FROM dbo.wfm_operacao_config"):
            self.row = r.config
        elif sql.startswith("SELECT TOP 1 1 FROM dbo.wfm_operacao_config WHERE operacao = ? AND excluida = 1"):
            self.row = (1,) if r.config and r.config[0] else None
        elif sql.startswith("SELECT ativo FROM dbo.operacoes"):
            self.row = (r.operacao_ativa,)
        elif sql.startswith("SELECT chave, ativo FROM dbo.wfm_tipos_escala"):
            self.row = (params[0], 0)
        elif sql.startswith("SELECT nome, operacao_base FROM dbo.wfm_tipos_escala"):
            self.row = ("Plantão", "TI")
        elif sql.startswith("SELECT TOP 1 1 FROM dbo.wfm_tipos_escala t WHERE t.nome"):
            self.row = (1,) if r.nome_em_uso else None
        elif sql.startswith("SELECT oc.operacao, oc.nome_escala"):
            self.rows = r.excluidas_lista
        elif sql.startswith("SELECT chave, nome, ativo FROM dbo.operacoes"):
            self.rows = [("TI", "TI", 1), ("OPA", "Operação A", 1)]
        elif sql.startswith("SELECT operacao_base, chave, nome, ativo FROM dbo.wfm_tipos_escala"):
            self.rows = [("TI", CHAVE, "Plantão", 0)]
        elif sql.startswith("SELECT operacao, ativa, excluida FROM dbo.wfm_operacao_config"):
            self.rows = [(CHAVE, 0, 1)]
        elif sql.startswith("SELECT operacao, excluida_em, atualizado_em FROM dbo.wfm_operacao_config"):
            self.rows = [(CHAVE, AGORA - timedelta(days=3), AGORA - timedelta(days=3))]
        elif sql.startswith(("UPDATE", "INSERT", "DELETE")):
            self.row = None

    def fetchone(self):
        return self.row

    def fetchall(self):
        return list(self.rows)


class _Conn:
    def __init__(self, repo):
        self.repo = repo

    def cursor(self):
        return _Cursor(self.repo)

    def commit(self):
        self.repo.commits += 1

    def rollback(self):
        self.repo.rollbacks += 1

    def close(self):
        pass


class RepoFalso(WfmRelatoriosRepositoryMixin, WfmGestaoRepositoryMixin, WfmRepositoryMixin):
    _wfm_v079_ok = True  # não roda o DDL

    def __init__(self, config=(True, None, None), operacao_ativa=1, nome_em_uso=False, excluidas_lista=()):
        self.config = config  # (excluida, excluida_em, atualizado_em)
        self.operacao_ativa = operacao_ativa
        self.nome_em_uso = nome_em_uso
        self.excluidas_lista = list(excluidas_lista)
        self.sqls: list = []
        self.auditoria: list[dict] = []
        self.commits = 0
        self.rollbacks = 0
        self.linhas_afetadas = 1
        self.relogio_sql = AGORA
        self.coletas = 0

    def _connect(self):
        return _Conn(self)

    def wfm_audit(self, cursor, user, **kwargs):
        self.auditoria.append(kwargs)

    def _wfm_garantir_v066(self, cursor):
        self.sqls.append(("GARANTIR_V066", ()))

    def _wfm_garantir_padroes(self, cursor, operacao):
        self.sqls.append(("GARANTIR_PADROES", ()))

    def _wfm_rel_coletar(self, cursor, user, operacao, ini, fim, id_operador, *, todos_da_escala=False, so_proprio=False):
        self.coletas += 1
        return {"operadores": [], "nomes": {}, "dias_escala": [], "presencas": {}, "extras": {}, "pausas": {}, "monitorias": None,
                "versoes": [], "trocas": [], "aprovacoes": []}

    def escritas(self):
        return [s for s, _ in self.sqls if s.startswith(("UPDATE", "INSERT", "DELETE", "GARANTIR"))]


def _erro(fn, *a, **k) -> HTTPException:
    with pytest.raises(HTTPException) as e:
        fn(*a, **k)
    return e.value


# ---------------------------------------------------------------- A) relatórios de escala excluída
@pytest.mark.parametrize("tipo", ["resumo", "escalas", "escalados", "presencas", "trocas", "aprovacoes"])
def test_relatorio_de_escala_excluida_e_consultavel_sem_gravar_nada(tipo):
    repo = RepoFalso()
    rel = repo.wfm_relatorio(_user(ROLE_ANALISTA_TI), CHAVE, tipo, "2026-11-01", "2026-11-30")
    assert rel["operacao"] == CHAVE and rel["tipo"] == tipo
    assert repo.coletas >= 1
    assert repo.escritas() == []  # nem semeio de contratos/turnos, nem DDL, nem alteração de histórico


def test_relatorio_painel_de_escala_excluida_tambem_funciona():
    repo = RepoFalso()
    rel = repo.wfm_relatorio(_user(ROLE_ANALISTA_TI), CHAVE, "painel", "2026-11-01", "2026-11-30")
    assert rel["tipo"] == "painel"


def test_outras_telas_continuam_bloqueadas_em_escala_excluida():
    repo = RepoFalso()
    u = _user(ROLE_ANALISTA_TI)
    cur = repo._connect().cursor()
    assert _erro(repo._wfm_exigir_operacao, cur, u, CHAVE).status_code == 404            # leitura comum (telas de trabalho)
    assert _erro(repo._wfm_exigir_operacao, cur, u, CHAVE, escrita=True).status_code == 404
    # escrita nunca é liberada pelo parâmetro de histórico
    assert _erro(repo._wfm_exigir_operacao, cur, u, CHAVE, escrita=True, permitir_excluida=True).status_code == 404
    assert repo._wfm_exigir_operacao(cur, u, CHAVE, permitir_excluida=True) == CHAVE


def test_relatorio_de_escala_excluida_respeita_o_escopo():
    repo = RepoFalso()
    fora = _user(ROLE_SUPERVISOR, operacoes=("OPA",))
    assert _erro(repo.wfm_relatorio, fora, CHAVE, "resumo", "2026-11-01", "2026-11-30").status_code == 403


def test_contexto_lista_escalas_excluidas_a_parte_sem_misturar_com_as_de_trabalho():
    repo = RepoFalso()
    ctx = repo.wfm_contexto(_user(ROLE_MANAGER, operacoes=()))
    assert [e["chave"] for e in ctx["escalas_excluidas"]] == [CHAVE]
    assert ctx["escalas_excluidas"][0]["nome"] == "TI · Plantão" and ctx["escalas_excluidas"][0]["excluida"] is True
    assert CHAVE not in {o["chave"] for o in ctx["operacoes"]}  # as telas de trabalho seguem sem a escala excluída
    assert ctx["pode_restaurar_escala"] is False


# ---------------------------------------------------------------- B) janela de 15 dias
def test_janela_de_15_dias():
    dentro = _situacao_restauro(AGORA - timedelta(days=14, hours=23), None, AGORA)
    assert dentro["restauravel"] and dentro["dias_restantes"] == 1
    limite = _situacao_restauro(AGORA - timedelta(days=JANELA_RESTAURAR_DIAS), None, AGORA)
    assert limite["restauravel"]  # exatamente 15 dias: ainda vale
    fora = _situacao_restauro(AGORA - timedelta(days=15, seconds=1), None, AGORA)
    assert not fora["restauravel"] and fora["dias_restantes"] == 0


def test_escala_excluida_antes_da_v079_usa_atualizado_em():
    s = _situacao_restauro(None, AGORA - timedelta(days=2), AGORA)
    assert s["restauravel"] and s["excluida_em"] == AGORA - timedelta(days=2)
    assert not _situacao_restauro(None, AGORA - timedelta(days=40), AGORA)["restauravel"]
    assert not _situacao_restauro(None, None, AGORA)["restauravel"]  # sem data não dá para provar a janela: bloqueia


def test_exclusao_preenche_excluida_em_e_por():
    repo = RepoFalso(config=(False, None, None))
    # a escala nunca teve histórico e é principal: cai no ramo lógico; a chave é a operação (não tipo)
    repo._wfm_exigir_operacao = lambda cursor, user, chave, **_: chave  # type: ignore[method-assign]
    assert repo.wfm_excluir_escala(_user(ROLE_ADMIN, extra=("wfm.escala.criar",)), "OPA")["logica"] is True
    update = next(s for s, _ in repo.sqls if s.startswith("UPDATE dbo.wfm_operacao_config SET excluida = 1"))
    assert "excluida_em = GETDATE()" in update and "excluida_por = ?" in update


# ---------------------------------------------------------------- C) restaurar
def test_restaurar_dentro_de_15_dias():
    repo = RepoFalso(config=(True, AGORA - timedelta(days=10), None))
    r = repo.wfm_restaurar_escala(_user(ROLE_ANALISTA_TI, extra=(RESTAURAR,)), CHAVE, ip="1.2.3.4", agora=AGORA)
    assert r == {"success": True, "chave": CHAVE}
    updates = [s for s, _ in repo.sqls if s.startswith("UPDATE")]
    assert any("excluida = 0, ativa = 1" in s for s in updates)
    assert any("wfm_tipos_escala SET ativo = 1" in s for s in updates)
    assert not any(s.startswith(("DELETE", "INSERT")) for s, _ in repo.sqls)  # histórico intacto
    assert len(repo.auditoria) == 1 and repo.auditoria[0]["acao"] == "restaurar_escala" and repo.auditoria[0]["operacao"] == CHAVE
    assert repo.commits == 1


def test_restaurar_fora_de_15_dias_devolve_409_em_portugues_sem_gravar():
    repo = RepoFalso(config=(True, AGORA - timedelta(days=16), None))
    e = _erro(repo.wfm_restaurar_escala, _user(ROLE_ANALISTA_TI, extra=(RESTAURAR,)), CHAVE, agora=AGORA)
    assert e.status_code == 409 and "15 dias" in e.detail and "terminou em 30/11/2026" in e.detail
    assert not any(s.startswith("UPDATE") for s, _ in repo.sqls) and repo.auditoria == []


def test_restaurar_escala_antiga_sem_excluida_em_usa_atualizado_em():
    ok = RepoFalso(config=(True, None, AGORA - timedelta(days=5)))
    assert ok.wfm_restaurar_escala(_user(ROLE_ANALISTA_TI, extra=(RESTAURAR,)), CHAVE, agora=AGORA)["success"]
    velha = RepoFalso(config=(True, None, AGORA - timedelta(days=30)))
    assert _erro(velha.wfm_restaurar_escala, _user(ROLE_ANALISTA_TI, extra=(RESTAURAR,)), CHAVE, agora=AGORA).status_code == 409


def test_restaurar_so_quando_esta_excluida_e_existe():
    assert _erro(RepoFalso(config=(False, None, AGORA)).wfm_restaurar_escala, _user(ROLE_ADMIN), CHAVE, agora=AGORA).status_code == 409
    assert _erro(RepoFalso(config=None).wfm_restaurar_escala, _user(ROLE_ADMIN), CHAVE, agora=AGORA).status_code == 404


def test_restaurar_bloqueia_operacao_inativa_e_nome_repetido():
    e1 = _erro(RepoFalso(config=(True, AGORA, None), operacao_ativa=0).wfm_restaurar_escala, _user(ROLE_ADMIN), CHAVE, agora=AGORA)
    assert e1.status_code == 409 and "inativa" in e1.detail
    e2 = _erro(RepoFalso(config=(True, AGORA, None), nome_em_uso=True).wfm_restaurar_escala, _user(ROLE_ADMIN), CHAVE, agora=AGORA)
    assert e2.status_code == 409 and "nome" in e2.detail


def test_restaurar_permissao_negada():
    repo = RepoFalso(config=(True, AGORA, None))
    # perfil de operação, mesmo com a chave ligada à mão: não é Tecnologia
    assert _erro(repo.wfm_restaurar_escala, _user(ROLE_SUPERVISOR, extra=(RESTAURAR,)), CHAVE, agora=AGORA).status_code == 403
    assert _erro(repo.wfm_restaurar_escala, _user(ROLE_MANAGER, operacoes=(), extra=(RESTAURAR,)), CHAVE, agora=AGORA).status_code == 403
    # perfil da Tecnologia sem a chave
    assert _erro(repo.wfm_restaurar_escala, _user(ROLE_ANALISTA_TI), CHAVE, agora=AGORA).status_code == 403
    assert _erro(repo.wfm_restaurar_escala, _user(ROLE_ADMIN, sem=(RESTAURAR,)), CHAVE, agora=AGORA).status_code == 403
    # a lista de excluídas exige o mesmo
    assert _erro(repo.wfm_escalas_excluidas, _user(ROLE_SUPERVISOR, extra=(RESTAURAR,))).status_code == 403
    assert not any(s.startswith("UPDATE") for s, _ in repo.sqls) and repo.auditoria == []


def test_restaurar_valida_o_escopo():
    repo = RepoFalso(config=(True, AGORA, None))
    ti_sem_escopo = _user(ROLE_ANALISTA_TI, operacoes=("OPA",), extra=(RESTAURAR,))
    assert _erro(repo.wfm_restaurar_escala, ti_sem_escopo, CHAVE, agora=AGORA).status_code == 403


def test_lista_de_excluidas_traz_prazo_e_marca_data_aproximada():
    linhas = [
        (CHAVE, None, AGORA - timedelta(days=4), "Ana", None, "Plantão", "TI", "TI"),           # com excluida_em
        ("OPA", None, None, None, AGORA - timedelta(days=20), None, None, "Operação A"),        # antiga (V079 ausente), fora do prazo
    ]
    repo = RepoFalso(excluidas_lista=linhas)
    r = repo.wfm_escalas_excluidas(_user(ROLE_ADMIN), agora=AGORA)
    por_chave = {i["chave"]: i for i in r["itens"]}
    assert por_chave[CHAVE]["restauravel"] and por_chave[CHAVE]["dias_restantes"] == 11 and por_chave[CHAVE]["data_aproximada"] is False
    assert por_chave["OPA"]["restauravel"] is False and por_chave["OPA"]["data_aproximada"] is True
    assert r["janela_dias"] == 15


# ---------------------------------------------------------------- permissão, rota, migration
def test_permissao_registrada_e_nao_vai_para_perfis_de_operacao():
    assert RESTAURAR in PERMISSION_DEFINITIONS and PERMISSION_DEFINITIONS[RESTAURAR].critical
    assert RESTAURAR in get_role_permissions(ROLE_ADMIN)
    assert RESTAURAR not in get_role_permissions(ROLE_SUPERVISOR)
    assert RESTAURAR not in get_role_permissions(ROLE_MANAGER)


def test_rotas_de_restaurar():
    from rh_api.routers.wfm import router

    rotas = {(r.path, m) for r in router.routes for m in getattr(r, "methods", set())}
    assert ("/wfm/escalas/{chave}/restaurar", "POST") in rotas and ("/wfm/escalas/excluidas", "GET") in rotas


def test_migration_v079_coincide_com_o_codigo_e_e_aditiva():
    sql = (MIGRATIONS / "V079__wfm_escala_exclusao_janela.sql").read_text(encoding="utf-8").replace("\r\n", "\n")
    assert sql == render_migration_exclusao_escala_sql()
    rollback = (MIGRATIONS / "V079__wfm_escala_exclusao_janela.rollback.sql").read_text(encoding="utf-8").replace("\r\n", "\n")
    assert rollback == render_rollback_exclusao_escala_sql()
    for coluna in ("excluida_em", "excluida_por"):
        assert f"COL_LENGTH('dbo.wfm_operacao_config', '{coluna}') IS NULL" in sql  # idempotente
        assert f"DROP COLUMN {coluna}" in rollback
    assert "UPDATE dbo.wfm_operacao_config" not in sql and "DELETE" not in sql  # nenhum dado existente é alterado
    assert len(schema_exclusao_escala_statements()) == 2


def test_bootstrap_do_wfm_inclui_as_colunas_novas():
    from rh_api.repositories import wfm_schema

    class Cur:
        def __init__(self):
            self.sqls = []

        def execute(self, sql, *a):
            self.sqls.append(sql)

    cur = Cur()
    wfm_schema.ensure_wfm_schema(cur)
    assert all(s in cur.sqls for s in schema_exclusao_escala_statements())


# ---------------------------------------------------------------- correções da revisão de segurança
def test_restaurar_corrida_update_sem_linhas_devolve_409_sem_auditoria():
    repo = RepoFalso(config=(True, AGORA - timedelta(days=1), None))
    repo.linhas_afetadas = 0
    e = _erro(repo.wfm_restaurar_escala, _user(ROLE_ANALISTA_TI, extra=(RESTAURAR,)), CHAVE, agora=AGORA)
    assert e.status_code == 409 and e.detail == "Esta escala já foi restaurada."
    assert repo.auditoria == [] and repo.rollbacks == 1 and repo.commits == 0
    assert not any("wfm_tipos_escala SET ativo = 1" in s for s, _ in repo.sqls)


def test_janela_usa_o_relogio_do_sql_e_nao_o_do_python():
    u = _user(ROLE_ANALISTA_TI, extra=(RESTAURAR,))
    # excluída há 10 dias pelo relógio do SQL: restaura
    ok = RepoFalso(config=(True, AGORA - timedelta(days=10), None))
    ok.relogio_sql = AGORA
    assert ok.wfm_restaurar_escala(u, CHAVE)["success"]
    assert any(s == "SELECT GETDATE()" for s, _ in ok.sqls)
    # o relógio do SQL já passou de 15 dias: bloqueia (o datetime.now() real, 2026+, não interfere)
    velha = RepoFalso(config=(True, AGORA - timedelta(days=10), None))
    velha.relogio_sql = AGORA + timedelta(days=6)
    assert _erro(velha.wfm_restaurar_escala, u, CHAVE).status_code == 409
    # a lista também usa o relógio do SQL
    lista = RepoFalso(excluidas_lista=[(CHAVE, None, AGORA - timedelta(days=4), "Ana", None, "Plantão", "TI", "TI")])
    assert lista.wfm_escalas_excluidas(_user(ROLE_ADMIN))["itens"][0]["dias_restantes"] == 11

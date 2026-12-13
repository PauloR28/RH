"""Etapa 4 (06/dez/2026) — histórico e relatórios intactos ao migrar operador, trocar supervisor e mexer na operação.

Testes sem banco (cursor roteirizado): conferem o SQL/parâmetros e o fluxo de cada regra. Nada aqui toca dados reais."""

from __future__ import annotations

import inspect
import json
import sys
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

API_DIR = Path(__file__).resolve().parents[1]
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

from rh_api.auth import AuthenticatedUser  # noqa: E402
from rh_api.rbac import ROLE_ADMIN, ROLE_CONTROL_DESK, ROLE_OPERATOR, ROLE_SUPERVISOR, get_role_permissions  # noqa: E402
from rh_api.repositories import equipes_admin, monitoria, monitoria_org, painel  # noqa: E402
from rh_api.repositories.equipes_admin import EquipesAdminRepositoryMixin  # noqa: E402
from rh_api.repositories.monitoria import MonitoriaRepositoryMixin, _supervisionados_pelo_snapshot  # noqa: E402
from rh_api.repositories.painel import PainelRepositoryMixin  # noqa: E402
from rh_api.repositories.security import TABELAS_COM_HISTORICO_DA_OPERACAO, SecurityRepositoryMixin  # noqa: E402
from rh_api.repositories.wfm import WfmRepositoryMixin  # noqa: E402
from rh_api.repositories.wfm_escala import WfmEscalaRepositoryMixin  # noqa: E402


class Cursor:
    """Cursor roteirizado: `rotas` = [(trecho do SQL, linhas)]; a primeira rota que casa responde."""

    def __init__(self, rotas=()):
        self.rotas = list(rotas)
        self.chamadas: list[tuple[str, tuple]] = []
        self._linhas: list = []
        self.connection = SimpleNamespace(commit=lambda: None)

    def execute(self, sql, params=()):
        self.chamadas.append((sql, tuple(params) if not isinstance(params, tuple) else params))
        self._linhas = []
        for trecho, linhas in self.rotas:
            if trecho in sql:
                self._linhas = list(linhas)
                break
        return self

    def fetchall(self):
        return list(self._linhas)

    def fetchone(self):
        return self._linhas[0] if self._linhas else None

    def sqls(self, trecho):
        return [c for c in self.chamadas if trecho in c[0]]


def _user(perfil, id_usuario, operacoes=()):
    return AuthenticatedUser(username=f"u{id_usuario}", id_usuario=id_usuario, nome="Teste", perfil=perfil,
                             operacoes=frozenset(operacoes), permissions=frozenset(get_role_permissions(perfil)))


# ---------------------------------------------------------------- item 1: migração não esconde o histórico da origem
class _Wfm(WfmRepositoryMixin, WfmEscalaRepositoryMixin):
    _wfm_v098_ok = True  # a V098 já está aplicada nestes testes (a leitura da opção responde "desligada")
    def _wfm_garantir_v066(self, cursor):
        pass

    def _wfm_garantir_padroes(self, cursor, operacao):
        pass

    def _wfm_equipe_ids(self, cursor, id_supervisor, operacao):
        return set()


PERIODO = (date(2027, 4, 1), date(2027, 4, 30))


def test_snapshot_publicado_traz_ids_so_do_periodo():
    snap = {"itens": [{"id_operador": 7, "data": "2027-04-10"}, {"id_operador": 8, "data": "2027-05-02"}, {"id_operador": 9}]}
    cur = Cursor([("wfm_escala_versoes", [(json.dumps(snap),)])])
    assert _Wfm()._wfm_ids_com_registro_no_periodo(cur, "CRF", *PERIODO) == {7}


def test_lista_em_periodo_aceita_vinculo_atual_ou_registro_e_lista_futura_so_vinculo():
    cur = Cursor([("wfm_escala_versoes", [(json.dumps({"itens": [{"id_operador": 7, "data": "2027-04-10"}]}),)])])
    repo = _Wfm()
    repo._wfm_operadores_visiveis(cur, _user(ROLE_ADMIN, 1), "CRF", todos_da_escala=True, historico=PERIODO)
    sql, params = cur.sqls("FROM dbo.usuarios u")[0]
    assert "LEFT JOIN dbo.usuarios_operacoes uo" in sql and "uo.id_usuario IS NOT NULL OR EXISTS" in sql
    for tabela in ("wfm_escala_itens", "wfm_presencas", "dbo.monitorias"):
        assert tabela in sql
    assert "dbo.monitoria_exclusoes ex WHERE ex.id_monitoria = hm.id_monitoria" in sql  # monitoria excluída não vale
    assert 7 in params
    # listas para escalar/atribuir (sem `historico`): continua exigindo o vínculo atual
    cur2 = Cursor()
    repo._wfm_operadores_visiveis(cur2, _user(ROLE_ADMIN, 1), "CRF", todos_da_escala=True)
    sql2, _ = cur2.sqls("FROM dbo.usuarios u")[0]
    assert "uo.id_usuario IS NOT NULL" in sql2 and "OR EXISTS (SELECT 1 FROM dbo.wfm_escala_itens hv" not in sql2


def test_operador_migrado_le_a_propria_linha_na_operacao_antiga_so_em_leitura_de_periodo():
    repo = _Wfm()
    operador = _user(ROLE_OPERATOR, 50, ["NEWE"])
    cur = Cursor([("usuarios_operacoes_historico", [(1,)])])
    assert "CRF" in repo._wfm_ops_leitura(cur, operador, "CRF", PERIODO)
    assert "CRF" not in repo._wfm_ops_leitura(cur, operador, "CRF", None)  # fora de histórico: escopo atual
    # sem passagem pela operação: nada muda
    assert "CRF" not in repo._wfm_ops_leitura(Cursor(), operador, "CRF", PERIODO)
    # perfis que não são Operador/Supervisor seguem o escopo atual
    cd = _user(ROLE_CONTROL_DESK, 51, ["NEWE"])
    assert "CRF" not in repo._wfm_ops_leitura(Cursor([("usuarios_operacoes_historico", [(1,)])]), cd, "CRF", PERIODO)


def test_exigir_operacao_vinculo_historico_so_para_leitura():
    repo = _Wfm()
    operador = _user(ROLE_OPERATOR, 50, ["NEWE"])
    rotas = [("usuarios_operacoes_historico", [(1,)]), ("FROM dbo.operacoes", [(1,)])]
    with pytest.raises(HTTPException) as e:  # sem o modo histórico: fora do escopo
        repo._wfm_exigir_operacao(Cursor(rotas), operador, "CRF", permitir_excluida=True)
    assert e.value.status_code == 403
    assert repo._wfm_exigir_operacao(Cursor(rotas), operador, "CRF", permitir_excluida=True, vinculo_historico=True) == "CRF"
    with pytest.raises(HTTPException) as e:  # escrita nunca abre pelo vínculo antigo
        repo._wfm_exigir_operacao(Cursor(rotas), operador, "CRF", escrita=True, vinculo_historico=True)
    assert e.value.status_code == 403
    with pytest.raises(HTTPException):  # nunca teve vínculo
        repo._wfm_exigir_operacao(Cursor([("FROM dbo.operacoes", [(1,)])]), operador, "CRF", vinculo_historico=True)


def test_relatorio_usa_o_modo_historico_e_o_historico_wfm_nao():
    from rh_api.repositories import wfm_historico, wfm_relatorios

    assert "vinculo_historico=True" in inspect.getsource(wfm_relatorios.WfmRelatoriosRepositoryMixin._wfm_rel_montar)
    assert "vinculo_historico" not in inspect.getsource(wfm_historico)  # log de auditoria da operação não abre a ex-membro


# ---------------------------------------------------------------- item 2: supervisor gravado na monitoria
class _Mon(MonitoriaRepositoryMixin):
    pass


def test_escopo_do_supervisor_usa_o_supervisor_gravado_e_cai_no_vinculo_atual_sem_snapshot():
    sup = _user(ROLE_SUPERVISOR, 30, ["CRF"])
    condicoes, params = _Mon()._mon_condicoes_escopo(sup)
    texto = " ".join(condicoes)
    assert "m.supervisores_json LIKE ?" in texto
    assert "ISNULL(m.supervisores_json, '') NOT LIKE" in texto and "usuarios_supervisores WHERE id_supervisor = ?" in texto
    assert params[-2:] == ['%"id_usuario": 30,%', 30]
    # planos de ação (alias p) não têm o snapshot: continuam no vínculo atual
    cond_p, params_p = _Mon()._mon_condicoes_escopo(sup, "p")
    assert "supervisores_json" not in " ".join(cond_p) and params_p[-1] == 30


def test_detalhe_snapshot_antigo_ve_novo_nao_e_sem_snapshot_mantem_atual():
    gravado = json.dumps([{"id_usuario": 30, "nome": "Antigo"}], ensure_ascii=False)
    assert _supervisionados_pelo_snapshot(gravado, 30, 5, set()) == {5}  # supervisor da época continua vendo
    assert _supervisionados_pelo_snapshot(gravado, 31, 5, {5}) == set()  # o novo supervisor não herda o passado
    assert _supervisionados_pelo_snapshot(None, 31, 5, {5}) == {5}  # monitoria antiga sem snapshot: vínculo atual
    assert _supervisionados_pelo_snapshot("[]", 31, 5, {5}) == {5}
    assert _supervisionados_pelo_snapshot("quebrado", 31, 5, {5}) == {5}


def test_formato_gravado_casa_com_o_padrao_do_filtro():
    gravado = monitoria._json([{"id_usuario": 30, "nome": "Ana"}, {"id_usuario": 31, "nome": "Bia"}])
    assert '"id_usuario": 30,' in gravado and '"id_usuario": 31,' in gravado


# ---------------------------------------------------------------- item 3: chave da operação com histórico
class _Sec(SecurityRepositoryMixin):
    def __init__(self):
        pass


def test_chave_em_uso_considera_wfm_e_diario():
    assert TABELAS_COM_HISTORICO_DA_OPERACAO == (
        "wfm_escala_itens", "wfm_presencas", "wfm_escala_versoes", "diario_dia", "wfm_operacao_config", "wfm_auditoria")

    class C(Cursor):
        def __init__(self, tabela_com_linha, ausentes=()):
            super().__init__()
            self.com_linha, self.ausentes = tabela_com_linha, set(ausentes)

        def execute(self, sql, params=()):
            super().execute(sql, params)
            if "OBJECT_ID" in sql:
                self._linhas = [(0 if any(f"dbo.{t}'" in sql for t in self.ausentes) else 1,)]
            elif f"FROM dbo.{self.com_linha} " in sql:
                self._linhas = [(1,)]
            return self

    assert _Sec()._operacao_em_uso_monitoria(C("wfm_presencas"), "CRF") is True
    assert _Sec()._operacao_em_uso_monitoria(C("diario_dia"), "CRF") is True
    assert _Sec()._operacao_em_uso_monitoria(C("wfm_auditoria"), "CRF") is True
    assert _Sec()._operacao_em_uso_monitoria(C("nenhuma"), "CRF") is False
    # tabela inexistente no ambiente não conta nem quebra
    assert _Sec()._operacao_em_uso_monitoria(C("diario_dia", ausentes=["diario_dia"]), "CRF") is False


def test_chave_em_uso_tambem_cobre_as_escalas_da_operacao():
    c = Cursor([("OBJECT_ID", [(1,)])])
    _Sec()._operacao_em_uso_monitoria(c, "CRF")
    consultas = [p for s, p in c.chamadas if "FROM dbo.wfm_presencas" in s]
    assert consultas == [("CRF", "CRF::%")]


# ---------------------------------------------------------------- item 6: migração tira a escala futura da origem
class _Eqa(EquipesAdminRepositoryMixin):
    def __init__(self):
        self.invalidadas, self.auditorias = [], []

    def _wfm_invalidar_trocas(self, cursor, user, operacao, id_operador, dia):
        self.invalidadas.append((operacao, id_operador, dia))

    def wfm_audit(self, cursor, user, **kw):
        self.auditorias.append(kw)


def test_migracao_retira_escala_de_amanha_em_diante_so_da_origem(monkeypatch):
    monkeypatch.setattr(equipes_admin, "_hoje", lambda: date(2027, 4, 10))
    cur = Cursor([("FROM dbo.wfm_escala_itens", [(1, "CRF", date(2027, 4, 11)), (2, "CRF::ESCALA-X", date(2027, 4, 12))])])
    repo = _Eqa()
    assert repo.eqa_retirar_escala_da_operacao(cur, None, 50, "CRF", "NEWE", ip="1") == 2
    sql, params = cur.sqls("SELECT id_item")[0]
    assert "data >= ?" in sql and "operacao = ? OR operacao LIKE ?" in sql
    assert params == (50, date(2027, 4, 11), "CRF", "CRF::%")  # amanhã; só A e A::...
    assert [p for s, p in cur.chamadas if s.startswith("DELETE FROM dbo.wfm_escala_itens")] == [(1,), (2,)]
    assert repo.invalidadas == [("CRF", 50, date(2027, 4, 11)), ("CRF::ESCALA-X", 50, date(2027, 4, 12))]
    assert {a["acao"] for a in repo.auditorias} == {"retirar_escala_migracao"} and {a["operacao"] for a in repo.auditorias} == {"CRF", "CRF::ESCALA-X"}


def test_migracao_sem_dias_futuros_nao_audita(monkeypatch):
    monkeypatch.setattr(equipes_admin, "_hoje", lambda: date(2027, 4, 10))
    repo = _Eqa()
    assert repo.eqa_retirar_escala_da_operacao(Cursor(), None, 50, "CRF", "NEWE") == 0
    assert repo.auditorias == [] and repo.invalidadas == []


def test_transferir_operacao_chama_retirada_e_sincronizacao_de_equipes():
    fonte = inspect.getsource(monitoria_org.MonitoriaOrgRepositoryMixin.mon_transferir_operacao)
    assert fonte.index("eqa_retirar_escala_da_operacao") < fonte.index("eqa_sincronizar_operadores") < fonte.index('acao="transferir_operacao"')


# ---------------------------------------------------------------- item 7: Painel em período passado inclui escala excluída
class _Pn(PainelRepositoryMixin):
    def __init__(self):
        self.chamadas = []

    def _wfm_exigir_operacao(self, cursor, user, operacao, **kw):
        self.chamadas.append((operacao, kw.get("permitir_excluida", False)))
        return operacao

    def _wfm_rel_coletar(self, cursor, user, operacao, ini, fim, id_operador):
        return {"operacao": operacao}


@pytest.mark.parametrize(("fim", "esperado"), [(date(2027, 3, 31), True), (date(2027, 4, 10), False)])
def test_painel_inclui_escala_excluida_so_em_periodo_passado(monkeypatch, fim, esperado):
    monkeypatch.setattr(painel, "_hoje", lambda: date(2027, 4, 10))
    monkeypatch.setattr(painel, "juntar_coletas", lambda partes: {"partes": partes})
    cur = Cursor([("wfm_tipos_escala", [("CRF::ESCALA-X",)])])
    repo = _Pn()
    dado = repo._pn_coletar(cur, _user(ROLE_ADMIN, 1), "CRF", date(2027, 3, 1), fim)
    assert repo.chamadas == [("CRF", esperado), ("CRF::ESCALA-X", esperado)]
    assert dado["chaves"] == ["CRF", "CRF::ESCALA-X"]


# ---------------------------------------------------------------- ressalva de segurança: ex-membro só vê o próprio dado
from rh_api.repositories.wfm_relatorios import WfmRelatoriosRepositoryMixin  # noqa: E402


class _RelEx(WfmRelatoriosRepositoryMixin, _Wfm):
    """Relatórios com o coletor trocado por um espião (só registra como foi chamado)."""

    def __init__(self, cursor):
        self.cursor = cursor
        self.coletas = []

    def _connect(self):
        return SimpleNamespace(cursor=lambda: self.cursor, commit=lambda: None, close=lambda: None)

    def _wfm_rel_coletar(self, cursor, user, operacao, ini, fim, id_operador, *, todos_da_escala=False, so_proprio=False):
        self.coletas.append({"todos": todos_da_escala, "so_proprio": so_proprio})
        return {"operadores": [], "nomes": {}, "dias_escala": [], "presencas": {}, "extras": {}, "pausas": {}, "monitorias": None,
                "versoes": [], "trocas": [], "aprovacoes": []}

    def _wfm_rel_painel(self, *a, **k):
        return {}


def _cursor_ex():
    return Cursor([("usuarios_operacoes_historico", [(1,)]), ("FROM dbo.operacoes", [(1,)])])


@pytest.mark.parametrize("tipo", ["escalados", "painel", "resumo"])
def test_ex_supervisor_nao_recebe_escala_inteira_nem_comparacao_entre_equipes(tipo):
    repo = _RelEx(_cursor_ex())
    ex = _user(ROLE_SUPERVISOR, 30, ["NEWE"])  # saiu da CRF: leitura só pelo vínculo histórico
    repo._wfm_rel_montar(ex, "CRF", tipo, "2027-04-01", "2027-04-30", None)
    assert repo.coletas and all(c["so_proprio"] and not c["todos"] for c in repo.coletas)


def test_supervisor_atual_continua_com_a_escala_inteira_em_escalados():
    repo = _RelEx(_cursor_ex())
    atual = _user(ROLE_SUPERVISOR, 30, ["CRF"])
    repo._wfm_rel_montar(atual, "CRF", "escalados", "2027-04-01", "2027-04-30", None)
    assert repo.coletas == [{"todos": True, "so_proprio": False}]


class _ColetaReal(WfmRelatoriosRepositoryMixin, _Wfm):
    pass


def _rotas_coleta():
    snap = json.dumps({"itens": [{"id_operador": 30, "data": "2027-04-10", "id_turno": 1}]})
    return [
        ("SELECT TOP 1 snapshot_json", [(snap,)]),
        ("FROM dbo.wfm_escala_versoes v", [(1, None, "Pub", 0, "", snap, "Aprov")]),
        ("FROM dbo.usuarios u", [(30, "Ex", "Sup", None, None, "c", "Ativo")]),
        ("FROM dbo.wfm_auditoria WHERE operacao", [(None, "Fulano", "Gestor", "aprovar_escala", "2027-04", "just", "{}")]),
    ]


@pytest.mark.parametrize(("so_proprio", "esperado"), [(True, 0), (False, 1)])
def test_ex_membro_nao_recebe_versoes_nem_aprovacoes_da_operacao(so_proprio, esperado):
    cur = Cursor(_rotas_coleta())
    cur.description = []
    dado = _ColetaReal()._wfm_rel_coletar(cur, _user(ROLE_SUPERVISOR, 30, ["NEWE"]), "CRF", *PERIODO, None, so_proprio=so_proprio)
    assert len(dado["versoes"]) == esperado and len(dado["aprovacoes"]) == esperado

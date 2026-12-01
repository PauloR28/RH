"""WFM — "Duplicar escala para outro mês" (01/12/2026): destino escolhido (padrão = mês seguinte, até 12 à frente, nunca mês
fechado), prévia e cópia opcional das pausas SÓ nos dias copiados.

Parte pura + repositório com banco falso (roda sempre, inclusive com RH_ENVIRONMENT=ci). O teste de integração no fim usa o
banco de DESENVOLVIMENTO e é pulado sem ele (mesma regra dos demais testes WFM)."""

from __future__ import annotations

import json
from datetime import date

import pytest
from fastapi import HTTPException
from test_wfm_trocas_integration import MES as MES_TROCA
from test_wfm_trocas_integration import _pausas, ctx  # noqa: F401  (ctx é o fixture do módulo de trocas)

from rh_api.auth import AuthenticatedUser
from rh_api.rbac import ROLE_CONTROL_DESK, ROLE_SUPERVISOR, get_role_permissions
from rh_api.repositories.wfm_gestao import (
    WfmGestaoRepositoryMixin,
    _desfazer_trocas,
    _meses_destino,
    _planejar_copia,
    _planejar_pausas,
    _somar_meses,
    _validar_destino,
)

OP = "OPDUP"
TURNO = 10
ORIGEM = "2027-03"  # 01/03/2027 é segunda-feira


def _user(perfil, id_usuario=9001):
    return AuthenticatedUser(username=f"dup_{perfil}", id_usuario=id_usuario, nome="Teste", perfil=perfil,
                             operacoes=frozenset([OP]), permissions=frozenset(get_role_permissions(perfil)))


def _erro(fn, *a, **k) -> HTTPException:
    with pytest.raises(HTTPException) as e:
        fn(*a, **k)
    return e.value


# ---------------------------------------------------------------- parte pura
def test_somar_meses_vira_o_ano():
    assert _somar_meses("2026-12", 1) == "2027-01"
    assert _somar_meses("2026-12", 12) == "2027-12"
    assert _somar_meses("2027-03", 10) == "2028-01"


def test_meses_destino_ate_12_a_frente_sem_os_fechados():
    meses = _meses_destino("2026-12", {"2027-02"})
    assert meses[0] == "2027-01" and meses[-1] == "2027-12" and "2027-02" not in meses and len(meses) == 11


def test_validar_destino():
    assert _validar_destino(ORIGEM, "2027-04", set()) == "2027-04"
    assert _validar_destino(ORIGEM, "2028-03", set()) == "2028-03"            # exatamente 12 meses
    assert _erro(_validar_destino, ORIGEM, "2027-4", set()).status_code == 400   # formato
    assert _erro(_validar_destino, ORIGEM, "2027-03", set()).status_code == 400  # mesmo mês
    assert _erro(_validar_destino, ORIGEM, "2027-01", set()).status_code == 400  # passado
    assert _erro(_validar_destino, ORIGEM, "2028-04", set()).status_code == 400  # 13 meses
    assert _erro(_validar_destino, ORIGEM, "2027-05", {"2027-05"}).status_code == 409  # fechado


def _linha(id_op, dia, turno=TURNO):
    return (id_op, dia, turno, None, None, False)


def test_planejar_copia_pula_dias_lancados_turno_inativo_e_quem_nao_e_valido():
    origem = {(1, date(2027, 3, 1)): _linha(1, date(2027, 3, 1)), (2, date(2027, 3, 1)): _linha(2, date(2027, 3, 1)),
              (3, date(2027, 3, 1)): _linha(3, date(2027, 3, 1), turno=99)}
    ocupados = {(1, date(2027, 4, 5))}
    copias = _planejar_copia(origem, ocupados, {TURNO}, {1, 2, 3}, ORIGEM, "2027-04")
    # 05/04 é a 1ª segunda de abril: copia a 1ª segunda de março (01/03). O operador 1 já tem 05/04 lançado.
    assert [(i["id_operador"], i["data"], f) for i, f in copias] == [(2, "2027-04-05", date(2027, 3, 1))]
    assert _planejar_copia(origem, set(), {TURNO}, {1}, ORIGEM, "2027-04")[0][0]["id_operador"] == 1  # só os válidos


def test_planejar_pausas_so_nos_dias_copiados_e_sem_pausa_no_destino():
    p = [{"ordem": 1, "tipo": "DESCANSO", "inicio": "10:00", "duracao_min": 10, "origem": "AUTO"}]
    pausas_origem = {(1, date(2027, 3, 1)): p, (2, date(2027, 3, 1)): p, (1, date(2027, 3, 8)): p}
    copiados = [(1, date(2027, 4, 5), date(2027, 3, 1)), (2, date(2027, 4, 5), date(2027, 3, 1))]
    plano = _planejar_pausas(copiados, pausas_origem, {(2, date(2027, 4, 5))})
    assert plano == {date(2027, 4, 5): {1: p}}   # 2 já tem pausa no destino; 08/03 não foi copiado


# ---------------------------------------------------------------- repositório com banco falso
def _mes(d: date) -> str:
    return f"{d.year}-{d.month:02d}"


class _Cursor:
    def __init__(self, repo):
        self.repo = repo
        self.rows: list = []
        self.rowcount = 0

    def execute(self, sql, params=()):
        r = self.repo
        self.rows, self.rowcount = [], 0
        if "FROM dbo.wfm_escalas WHERE operacao = ? AND fechada = 1" in sql:
            _, ini, fim = params
            self.rows = [(m,) for m in r.fechados if ini < m <= fim]
        elif sql.startswith("SELECT id_operador, data, id_turno") and "wfm_escala_itens" in sql:
            self.rows = [(i, d, t, None, None, False) for (i, d), t in r.itens.items() if _mes(d) == params[1]]
        elif sql.startswith("SELECT id_operador, data FROM dbo.wfm_escala_itens"):
            self.rows = [(i, d) for (i, d) in r.itens if _mes(d) == params[1]]
        elif sql.startswith("SELECT id_turno FROM dbo.wfm_turnos"):
            self.rows = [(t,) for t in sorted(r.turnos_ativos)]
        elif "FROM dbo.wfm_trocas" in sql:
            op, estado, ini, fim = params[0], params[1], params[2], params[3]
            self.rows = [(t["id_a"], t["id_b"], json.dumps(t["base"])) for t in sorted(r.trocas, key=lambda t: t["ordem"])
                         if t["operacao"] == op and t["estado"] == estado and (ini <= t["data_a"] <= fim or ini <= t["data_b"] <= fim)]
        elif "FROM dbo.wfm_pausas" in sql and sql.startswith("SELECT"):
            _, ini, fim = params
            self.rows = sorted((i, d, o, *v) for (i, d, o), v in r.pausas.items() if ini <= d <= fim)
        elif sql.startswith("INSERT INTO dbo.wfm_pausas"):
            op, i, d, ordem, tipo, inicio, dur, _autor, origem = params[:9]
            if (i, d, ordem) not in r.pausas:
                r.pausas[(i, d, ordem)] = (tipo, inicio, dur, origem)
                self.rowcount = 1
        else:
            raise AssertionError(f"SQL inesperado no teste: {sql}")

    def fetchall(self):
        return list(self.rows)


class _Conn:
    def __init__(self, repo):
        self.repo = repo

    def cursor(self):
        return _Cursor(self.repo)

    def commit(self):
        pass

    def close(self):
        pass


class RepoFalso(WfmGestaoRepositoryMixin):
    def __init__(self, itens, pausas=None, fechados=(), operadores=(1, 2), equipe=(), trocas=(), turnos_ativos=(TURNO,)):
        self.itens = dict(itens)          # (id_operador, data) -> id_turno
        self.pausas = dict(pausas or {})  # (id_operador, data, ordem) -> (tipo, inicio, duracao, origem)
        self.fechados = set(fechados)
        self.operadores = operadores
        self.equipe = set(equipe)
        self.trocas = list(trocas)                # dicts: operacao, estado, id_a, id_b, data_a, data_b, base, ordem
        self.turnos_ativos = set(turnos_ativos)
        self.salvos: list[tuple[str, list]] = []
        self.auditoria: list[dict] = []

    def _connect(self):
        return _Conn(self)

    def _wfm_exigir_operacao(self, cursor, user, chave, **_):
        return chave

    def _wfm_todos_operadores(self, cursor, operacao):
        return [{"id_usuario": i} for i in self.operadores]

    def _wfm_equipe_ids(self, cursor, id_usuario, operacao):
        return set(self.equipe)

    def wfm_salvar_itens(self, user, operacao, ano_mes, itens, *, ip=""):
        for i in itens:
            assert (i["id_operador"], date.fromisoformat(i["data"])) not in self.itens, "sobrescreveu dia lançado"
            self.itens[(i["id_operador"], date.fromisoformat(i["data"]))] = i["id_turno"]
        self.salvos.append((ano_mes, itens))
        return {"success": True, "alteradas": len(itens)}

    def _wfm_escalados_do_dia(self, cursor, operacao, dia):
        return {i: {"codigo": "M", "entrada": "08:00", "saida": "16:00"} for (i, d) in self.itens if d == dia}

    def wfm_audit(self, cursor, user, **kwargs):
        self.auditoria.append(kwargs)


PAUSAS_OK = (("DESCANSO", "10:00", 10, "MANUAL"), ("REFEICAO", "12:00", 20, "MANUAL"), ("DESCANSO", "14:00", 10, "MANUAL"))


def _cenario(**kw):
    # Operadores 1 e 2 trabalham nas segundas de março. O 1 já tem 12/04 lançado (que copiaria 08/03).
    itens = {(i, date(2027, 3, d)): TURNO for i in (1, 2) for d in (1, 8, 15, 22, 29)}
    itens[(1, date(2027, 4, 12))] = TURNO
    pausas = {}
    for dia in (1, 8):  # pausas do operador 1 em 01/03 (-> 05/04) e 08/03 (-> 12/04, que NÃO é copiado)
        for ordem, (tipo, ini, dur, origem) in enumerate(PAUSAS_OK, start=1):
            pausas[(1, date(2027, 3, dia), ordem)] = (tipo, ini, dur, origem)
    pausas[(2, date(2027, 4, 5), 1)] = ("DESCANSO", "15:00", 10, "MANUAL")  # o destino já tem pausa do operador 2 em 05/04
    return RepoFalso(itens, pausas, **kw)


def test_destino_padrao_e_o_mes_seguinte_e_nao_sobrescreve_dia_lancado():
    repo = _cenario()
    r = repo.wfm_duplicar_escala_mes(_user(ROLE_CONTROL_DESK), OP, ORIGEM)
    assert r["ano_mes"] == "2027-04" and repo.salvos[0][0] == "2027-04"
    assert r["colaboradores"] == 2 and r["dias_copiados"] == 7   # 2 x 4 segundas de abril, menos 12/04 do operador 1
    assert r["pausas_copiadas"] == 0 and not r["manter_pausas"]  # sem manter_pausas: nenhuma pausa nova
    assert repo.auditoria[-1]["acao"] == "duplicar_escala_mes" and repo.auditoria[-1]["depois"]["destino"] == "2027-04"


def test_manter_pausas_copia_so_nos_dias_copiados_e_nao_mexe_no_que_existe():
    repo = _cenario()
    antes = dict(repo.pausas)
    r = repo.wfm_duplicar_escala_mes(_user(ROLE_CONTROL_DESK), OP, ORIGEM, ano_mes_destino="2027-04", manter_pausas=True)
    assert r["pausas_copiadas"] == 3
    novas = {k: v for k, v in repo.pausas.items() if k not in antes}
    assert set(novas) == {(1, date(2027, 4, 5), o) for o in (1, 2, 3)}                   # só 05/04 (copiado de 01/03)
    assert all(repo.pausas[k] == v for k, v in antes.items())                            # nada existente foi alterado
    assert not any(k[:2] == (1, date(2027, 4, 12)) for k in repo.pausas)                  # dia já lançado: sem pausa nova
    assert repo.auditoria[-1]["depois"]["manter_pausas"] is True and repo.auditoria[-1]["depois"]["pausas_copiadas"] == 3


def test_destino_escolhido_invalido_passado_acima_de_12_ou_fechado():
    cd = _user(ROLE_CONTROL_DESK)
    for destino, codigo in (("2027-13", 400), ("2027-02", 400), ("2027-03", 400), ("2028-04", 400), ("2027-06", 409)):
        repo = _cenario(fechados={"2027-06"})
        assert _erro(repo.wfm_duplicar_escala_mes, cd, OP, ORIGEM, ano_mes_destino=destino).status_code == codigo
        assert repo.salvos == [] and repo.auditoria == []
    repo = _cenario()
    r = repo.wfm_duplicar_escala_mes(cd, OP, ORIGEM, ano_mes_destino="2027-06")
    assert r["ano_mes"] == "2027-06"


def test_supervisor_so_copia_a_propria_equipe():
    repo = _cenario(equipe={2})
    r = repo.wfm_duplicar_escala_mes(_user(ROLE_SUPERVISOR), OP, ORIGEM, manter_pausas=True)
    assert r["colaboradores"] == 1 and {i["id_operador"] for _, lote in repo.salvos for i in lote} == {2}
    assert r["pausas_copiadas"] == 0   # o 2 não tem pausas na origem e a pausa dele em 05/04 continua sozinha
    assert repo.pausas[(2, date(2027, 4, 5), 1)] == ("DESCANSO", "15:00", 10, "MANUAL")


def test_nada_a_copiar_e_origem_vazia():
    repo = _cenario()
    cd = _user(ROLE_CONTROL_DESK)
    repo.wfm_duplicar_escala_mes(cd, OP, ORIGEM)
    assert _erro(repo.wfm_duplicar_escala_mes, cd, OP, ORIGEM).status_code == 409        # abril já preenchido
    assert _erro(RepoFalso({}).wfm_duplicar_escala_mes, cd, OP, ORIGEM).status_code == 422


def test_previa():
    cd = _user(ROLE_CONTROL_DESK)
    p = _cenario(fechados={"2027-04"}).wfm_previa_duplicar_escala_mes(cd, OP, ORIGEM)
    assert p["ano_mes_destino"] == "2027-05" and "2027-04" not in p["meses_destino"] and len(p["meses_destino"]) == 11
    p = _cenario().wfm_previa_duplicar_escala_mes(cd, OP, ORIGEM, "2027-04")
    assert p["colaboradores"] == 2 and p["dias_lancados_destino"] == 1 and p["tem_pausas_origem"] is True
    p = _cenario(equipe={2}).wfm_previa_duplicar_escala_mes(_user(ROLE_SUPERVISOR), OP, ORIGEM, "2027-04")
    assert p["colaboradores"] == 1 and p["tem_pausas_origem"] is False and p["dias_lancados_destino"] == 0
    assert _erro(_cenario().wfm_previa_duplicar_escala_mes, cd, OP, ORIGEM, "2028-05").status_code == 400


def test_quem_nao_cria_escala_nao_duplica_nem_ve_previa():
    from rh_api.rbac import ROLE_OPERATOR

    op = _user(ROLE_OPERATOR)
    assert _erro(_cenario().wfm_duplicar_escala_mes, op, OP, ORIGEM).status_code == 403
    assert _erro(_cenario().wfm_previa_duplicar_escala_mes, op, OP, ORIGEM).status_code == 403


def test_schema_retrocompativel_e_rota_da_previa():
    from rh_api.routers.wfm import router
    from rh_api.schemas.wfm import DuplicarEscalaMesRequest

    req = DuplicarEscalaMesRequest(operacao=OP, ano_mes=ORIGEM)
    assert req.ano_mes_destino is None and req.manter_pausas is False
    rotas = {(r.path, m) for r in router.routes for m in getattr(r, "methods", set())}
    assert ("/wfm/escalas/duplicar-mes/previa", "GET") in rotas and ("/wfm/escalas/duplicar-mes", "POST") in rotas


# ---------------------------------------------------------------- integração (banco de DEV)
def test_integracao_dev_duplicar_maio_com_pausas(ctx):  # noqa: F811 (ctx = fixture do módulo de trocas)
    c = ctx
    # A trabalha no sábado 06/03 (turno M); 01/05/2027 é o 1º sábado de maio e copia 06/03.
    c.repo.wfm_salvar_pausas(c.cd, c.op, f"{MES_TROCA}-06", [{"id_operador": c.id_a, "pausas": _pausas(["09:00", "11:00", "13:00"])}])
    previa = c.repo.wfm_previa_duplicar_escala_mes(c.cd, c.op, MES_TROCA, "2027-05")
    assert previa["tem_pausas_origem"] and previa["colaboradores"] >= 1
    r = c.repo.wfm_duplicar_escala_mes(c.cd, c.op, MES_TROCA, ano_mes_destino="2027-05", manter_pausas=True)
    assert r["ano_mes"] == "2027-05" and r["pausas_copiadas"] == 3
    dia = c.repo.wfm_get_pausas_dia(c.cd, c.op, "2027-05-01")
    item = next(i for i in dia["operadores"] if i["id_operador"] == c.id_a)
    assert [p["inicio"] for p in item["pausas"]] == ["09:00", "11:00", "13:00"]
    assert _erro(c.repo.wfm_duplicar_escala_mes, c.cd, c.op, MES_TROCA, ano_mes_destino="2027-05").status_code == 409


# ---------------------------------------------------------------- duplicação parte da escala ORIGINAL, sem as trocas (01/12/2026)
# Bug em produção: trocas aprovadas deixavam o colaborador com MAN e INT no mesmo mês e a cópia reproduzia isso (422 de
# turnos repetidos). Regra do Paulo: a duplicada é aplicada sobre a escala original, sem assumir as trocas.
MAN, INT = 21, 22
PAUSAS_B = (("DESCANSO", "11:00", 10, "MANUAL"), ("REFEICAO", "13:00", 20, "MANUAL"), ("DESCANSO", "15:00", 10, "MANUAL"))


def _troca(dia, estado="APROVADA", operacao=OP, ordem=1, base_a=MAN, base_b=INT):
    d = date(2027, 3, dia) if isinstance(dia, int) else dia
    return {"operacao": operacao, "estado": estado, "id_a": 1, "id_b": 2, "data_a": d, "data_b": d, "ordem": ordem,
            "base": [{"id_operador": 1, "data": d.isoformat(), "id_turno": base_a, "versao_linha": 1},
                     {"id_operador": 2, "data": d.isoformat(), "id_turno": base_b, "versao_linha": 1}]}


def _cenario_trocas(trocas):
    # Original: operador 1 = MAN e operador 2 = INT, de segunda a sexta de março. A troca aprovada de 10/03 (quarta) já foi
    # aplicada: hoje 1 tem INT e 2 tem MAN nesse dia, e as pausas foram trocadas junto.
    itens = {}
    for d in range(1, 32):
        dia = date(2027, 3, d)
        if dia.weekday() < 5:
            itens[(1, dia)], itens[(2, dia)] = MAN, INT
    itens[(1, date(2027, 3, 10))], itens[(2, date(2027, 3, 10))] = INT, MAN
    pausas = {}
    for ordem, v in enumerate(PAUSAS_B, start=1):
        pausas[(1, date(2027, 3, 10), ordem)] = v           # eram do operador 2
    for ordem, v in enumerate(PAUSAS_OK, start=1):
        pausas[(2, date(2027, 3, 10), ordem)] = v           # eram do operador 1
    return RepoFalso(itens, pausas, trocas=trocas, turnos_ativos=(MAN, INT))


def _turnos_no_destino(repo, id_op):
    return {t for (i, d), t in repo.itens.items() if i == id_op and d.month == 4}


def test_troca_aprovada_e_desconsiderada_turnos_e_pausas_originais():
    repo = _cenario_trocas([_troca(10)])
    antes_origem = {k: v for k, v in repo.itens.items() if k[1].month == 3}
    r = repo.wfm_duplicar_escala_mes(_user(ROLE_CONTROL_DESK), OP, ORIGEM, ano_mes_destino="2027-04", manter_pausas=True)
    assert _turnos_no_destino(repo, 1) == {MAN} and _turnos_no_destino(repo, 2) == {INT}
    assert repo.itens[(1, date(2027, 4, 14))] == MAN and repo.itens[(2, date(2027, 4, 14))] == INT  # 14/04 copia 10/03
    assert r["pausas_copiadas"] == 6
    assert [repo.pausas[(1, date(2027, 4, 14), o)][1] for o in (1, 2, 3)] == ["10:00", "12:00", "14:00"]  # pausas originais do 1
    assert [repo.pausas[(2, date(2027, 4, 14), o)][1] for o in (1, 2, 3)] == ["11:00", "13:00", "15:00"]
    assert {k: v for k, v in repo.itens.items() if k[1].month == 3} == antes_origem   # a origem não é alterada


def test_previa_usa_a_escala_original():
    p = _cenario_trocas([_troca(10)]).wfm_previa_duplicar_escala_mes(_user(ROLE_CONTROL_DESK), OP, ORIGEM, "2027-04")
    assert p["colaboradores"] == 2 and p["tem_pausas_origem"] is True


def test_troca_desfeita_de_outra_operacao_ou_de_outro_mes_e_ignorada():
    # Sem a troca aprovada de 10/03 entre elas, a cópia assume o estado atual (1 com INT em 10/03 -> 14/04).
    outras = [_troca(10, estado="DESFEITA"), _troca(10, operacao="OUTRA"), _troca(date(2027, 2, 24), ordem=2)]
    repo = _cenario_trocas(outras)
    repo.wfm_duplicar_escala_mes(_user(ROLE_CONTROL_DESK), OP, ORIGEM, ano_mes_destino="2027-04")
    assert repo.itens[(1, date(2027, 4, 14))] == INT and repo.itens[(2, date(2027, 4, 14))] == MAN


def test_desfazer_trocas_vale_a_mais_antiga_e_ignora_dias_fora_do_mes():
    dias = [date(2027, 3, d) for d in range(1, 32)]
    d = date(2027, 3, 10)
    origem = {(1, d): (1, d, INT, "09:00", "17:00", False), (2, d): (2, d, MAN, "07:00", "15:00", False)}
    pausas = {(1, d): ["p_de_2"], (2, d): ["p_de_1"]}
    primeira = _troca(10, ordem=1)
    segunda = _troca(10, ordem=2, base_a=INT, base_b=MAN)                      # base de uma troca posterior: não vale
    fora = {**_troca(10), "base": [{"id_operador": 1, "data": "2027-04-01", "id_turno": None}]}
    nova, novas_p = _desfazer_trocas(origem, pausas, [(t["id_a"], t["id_b"], t["base"]) for t in (primeira, segunda, fora)], dias)
    assert nova[(1, d)] == (1, d, MAN, "07:00", "15:00", False) and nova[(2, d)] == (2, d, INT, "09:00", "17:00", False)
    assert novas_p == {(1, d): ["p_de_1"], (2, d): ["p_de_2"]}
    assert origem[(1, d)][2] == INT                                               # entrada não é alterada


def test_desfazer_trocas_sem_escala_no_original_e_parceiro_divergente():
    dias = [date(2027, 3, d) for d in range(1, 32)]
    d = date(2027, 3, 10)
    # 1 estava de folga (None) e recebeu MAN de 2, mas depois foi editado para o turno 99; 2 tinha MAN. O parceiro (1) não
    # está mais com MAN: o 2 volta só com o turno, sem horário ajustado e sem pausas.
    origem = {(1, d): (1, d, 99, None, None, False), (2, d): (2, d, INT, "09:00", "17:00", False)}
    base = [{"id_operador": 1, "data": d.isoformat(), "id_turno": None}, {"id_operador": 2, "data": d.isoformat(), "id_turno": MAN}]
    nova, novas_p = _desfazer_trocas(origem, {(1, d): ["x"]}, [(1, 2, base)], dias)
    assert (1, d) not in nova and nova[(2, d)] == (2, d, MAN, None, None, False) and novas_p == {}

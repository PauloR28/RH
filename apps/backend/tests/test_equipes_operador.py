"""Janela de resumo do operador (tela Equipes, etapa 7): regras puras, escopo, resumo, exportação e férias (cursor roteirizado).

Sem banco: o cursor responde por trecho do SQL. Dados sintéticos (ZZTESTE)."""

from __future__ import annotations

import sys
from datetime import date, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

API_DIR = Path(__file__).resolve().parents[1]
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

from rh_api.rbac import (  # noqa: E402
    ROLE_ADMIN,
    ROLE_CONTROL_DESK,
    ROLE_MANAGER,
    ROLE_OPERATOR,
    ROLE_SUPERVISOR,
    get_role_permissions,
)
from rh_api.repositories.equipes_ferias import EquipesFeriasRepositoryMixin  # noqa: E402
from rh_api.repositories.equipes_operador import EquipesOperadorRepositoryMixin  # noqa: E402
from rh_api.repositories.wfm import WfmRepositoryMixin  # noqa: E402
from rh_api.services import equipe_operador as eo  # noqa: E402
from rh_api.services.wfm_montagem import TurnoModelo  # noqa: E402

HOJE = date(2026, 12, 9)  # quarta-feira
AGORA = datetime(2026, 12, 9, 10, 30)


# ---------------------------------------------------------------- regras puras
def _reg(dia: str, status: str, categoria: str | None, operacao: str = "ZZTESTE", obs: str = "") -> dict:
    return {"data": date.fromisoformat(dia), "status": status, "categoria": categoria, "operacao": operacao, "observacao": obs}


def test_contar_presencas_por_categoria_e_absenteismo():
    por_dia = eo.classificar_dias([
        _reg("2026-12-01", "PRESENTE", "PRESENTE"), _reg("2026-12-02", "SERVICO_EXTERNO", "PRESENTE"),
        _reg("2026-12-03", "FALTA", "FALTA"), _reg("2026-12-04", "ATESTADO", "JUSTIFICADA"),
        _reg("2026-12-05", "FERIAS", "AUSENCIA_PLANEJADA"), _reg("2026-12-06", "TURNOVER", "FORA_CALCULO"),
        _reg("2026-12-07", "XYZ", None),  # status desconhecido: fora das contas
        _reg("2026-10-01", "FALTA", "FALTA"),  # fora da janela de 60 dias
    ], {})
    r = eo.contar_presencas(por_dia, date(2026, 10, 11), HOJE)
    assert (r["presencas"], r["faltas_injustificadas"], r["faltas_justificadas"], r["faltas"], r["ausencias_planejadas"]) == (2, 1, 1, 2, 1)
    assert r["dias_apurados"] == 4
    assert r["absenteismo_pct"] == 50.0
    assert r["periodo"] == {"ini": "2026-10-11", "fim": "2026-12-09", "dias": 60}


def test_contar_sem_dados_nao_inventa_percentual():
    assert eo.contar_presencas({}, date(2026, 10, 11), HOJE)["absenteismo_pct"] is None


def test_classificar_dia_em_duas_escalas_prefere_a_principal():
    por_dia = eo.classificar_dias(
        [_reg("2026-12-01", "FALTA", "FALTA", operacao="ZZTESTE::A"), _reg("2026-12-01", "PRESENTE", "PRESENTE", operacao="ZZTESTE")], {}, "ZZTESTE",
    )
    assert len(por_dia) == 1 and por_dia[date(2026, 12, 1)]["status"] == "PRESENTE"


def test_categoria_do_personalizado_vem_do_mapa():
    por_dia = eo.classificar_dias([{"data": "2026-12-01", "status": "LICENCA", "operacao": "X"}], {"LICENCA": "AUSENCIA_PLANEJADA"})
    assert por_dia[date(2026, 12, 1)]["categoria"] == "AUSENCIA_PLANEJADA"


def test_pagina_historico_mais_recente_primeiro_e_limites():
    por_dia = {date(2026, 12, d): {"data": date(2026, 12, d), "status": "PRESENTE", "categoria": "PRESENTE", "observacao": ""} for d in range(1, 8)}
    p = eo.pagina_historico(por_dia, lambda r: "P", lambda r: "Presente", 2, 3)
    assert [i["data"] for i in p["itens"]] == ["2026-12-04", "2026-12-03", "2026-12-02"]
    assert (p["pagina"], p["limite"], p["total"], p["paginas"]) == (2, 3, 7, 3)
    assert eo.pagina_historico(por_dia, lambda r: "P", lambda r: "x", 99, 3)["pagina"] == 3  # página fora do fim volta para a última
    assert eo.pagina_historico(por_dia, lambda r: "P", lambda r: "x", 1, 1000)["limite"] == 100


def test_horas_do_mes_so_presentes_com_turno():
    minutos = {date(2026, 12, 1): 380, date(2026, 12, 2): 380, date(2026, 12, 3): 0}
    r = eo.horas_do_mes([date(2026, 12, 1), date(2026, 12, 2), date(2026, 12, 3), date(2026, 11, 30), date(2026, 12, 20)], minutos, HOJE)
    assert r["minutos"] == 760 and r["hhmm"] == "12:40" and r["horas"] == 12.67
    assert (r["dias_presentes"], r["dias_somados"], r["dias_presentes_sem_turno"]) == (3, 2, 1)  # 30/11 e 20/12 ficam de fora


@pytest.mark.parametrize(
    ("agora", "esperado"),
    [
        (datetime(2026, 12, 9, 7, 0), ("10:00", "14:20", False, False)),  # antes de entrar
        (datetime(2026, 12, 9, 10, 30), ("12:00", "14:20", False, True)),  # no meio: a de 10:00 já passou
        (datetime(2026, 12, 9, 12, 0), (None, "14:20", False, True)),  # a pausa das 12:00 não é mais "futura"
        (datetime(2026, 12, 9, 14, 20), (None, None, True, True)),  # turno encerrado
        (datetime(2026, 12, 9, 18, 0), (None, None, True, True)),
    ],
)
def test_proximas_marcas_turno_diurno(agora, esperado):
    turno = {"tipo": "TRABALHO", "entrada": "08:00", "saida": "14:20"}
    r = eo.proximas_marcas(agora, turno, [{"inicio": "10:00", "duracao_min": 10, "tipo": "DESCANSO"}, {"inicio": "12:00", "duracao_min": 20, "tipo": "REFEICAO"}])
    assert (r["proxima_pausa"], r["proxima_saida"], r["turno_encerrado"], r["turno_iniciado"]) == esperado


def test_proximas_marcas_sem_pausa_futura_e_turno_noturno():
    turno = {"tipo": "TRABALHO", "entrada": "22:00", "saida": "06:00"}
    pausas = [{"inicio": "00:30", "duracao_min": 20, "tipo": "REFEICAO"}]
    assert eo.proximas_marcas(datetime(2026, 12, 9, 23, 30), turno, pausas)["proxima_pausa"] == "00:30"  # depois da meia-noite, na linha do turno
    assert eo.proximas_marcas(datetime(2026, 12, 9, 23, 30), turno, [])["proxima_pausa"] is None
    assert eo.proximas_marcas(datetime(2026, 12, 9, 23, 30), turno, pausas)["proxima_saida"] == "06:00"


@pytest.mark.parametrize("turno", [None, {"tipo": "FOLGA"}, {"tipo": "FERIAS"}, {"tipo": "TRABALHO", "entrada": None, "saida": None}])
def test_proximas_marcas_sem_turno_de_trabalho(turno):
    r = eo.proximas_marcas(AGORA, turno, [{"inicio": "11:00", "duracao_min": 10, "tipo": "DESCANSO"}])
    assert r["proxima_pausa"] is None and r["proxima_saida"] is None and r["turno_encerrado"] is False


def test_descrever_dia_trabalho_folga_ferias_e_sem_escala():
    assert eo.descrever_dia(HOJE, {"codigo": "T1", "tipo": "TRABALHO", "entrada": "08:00", "saida": "14:20"})["horario"] == "08:00–14:20"
    folga = eo.descrever_dia(HOJE, {"codigo": "FOLGA", "tipo": "FOLGA", "entrada": "08:00", "saida": "14:20"})
    assert folga["situacao"] == "FOLGA" and folga["horario"] is None
    assert eo.descrever_dia(HOJE, {"codigo": "FER", "tipo": "FERIAS"})["rotulo"] == "Férias"
    vazio = eo.descrever_dia(HOJE, None)
    assert vazio["situacao"] == "SEM_ESCALA" and vazio["turno"] is None and vazio["dia_semana"] == "Qua"


def test_dias_de_ferias_saida_ate_a_vespera_da_volta():
    assert eo.dias_de_ferias(date(2026, 12, 28), date(2027, 1, 2)) == [date(2026, 12, 28), date(2026, 12, 29), date(2026, 12, 30), date(2026, 12, 31), date(2027, 1, 1)]
    with pytest.raises(ValueError, match="depois"):
        eo.dias_de_ferias(date(2026, 12, 28), date(2026, 12, 28))
    with pytest.raises(ValueError, match="no máximo"):
        eo.dias_de_ferias(date(2026, 1, 1), date(2026, 4, 1))


# ---------------------------------------------------------------- cursor roteirizado
class Cursor:
    """Responde pelo primeiro trecho (na ordem) que aparece no SQL; guarda tudo o que foi executado."""

    def __init__(self, regras):
        self.regras, self.chamadas, self._linhas = list(regras), [], []

    def execute(self, sql, params=()):
        self.chamadas.append((" ".join(sql.split()), tuple(params) if not isinstance(params, tuple) else params))
        self._linhas = []
        for trecho, linhas in self.regras:
            if trecho in sql:
                self._linhas = list(linhas(params) if callable(linhas) else linhas)
                break
        return self

    def fetchone(self):
        return self._linhas[0] if self._linhas else None

    def fetchall(self):
        return list(self._linhas)

    def sqls(self, trecho: str) -> list[tuple]:
        return [c for c in self.chamadas if trecho in c[0]]


class Conexao:
    def __init__(self, cursor):
        self._cursor, self.commits, self.fechada = cursor, 0, False

    def cursor(self):
        return self._cursor

    def commit(self):
        self.commits += 1

    rollbacks = 0

    def rollback(self):
        self.rollbacks += 1

    def close(self):
        self.fechada = True


TURNOS = {
    1: TurnoModelo(1, "T1", "TRABALHO", "08:00", "14:20", ((60, 10, "DESCANSO"),)),
    2: TurnoModelo(2, "FOLGA", "FOLGA"),
    3: TurnoModelo(3, "FER", "FERIAS"),
}
LINHA_OPERADOR = (5, "Ana", "ZZTESTE", ROLE_OPERATOR, "Ativo", 7, "Verde", "Rafael", "Costa")


def _item(dia: int, turno: int, op: str = "ZZTESTE", ajuste=(None, None)):
    return (op, date(2026, 12, dia), turno, *ajuste)


def _linhas_escala():
    # 1-4, 7-9 e 10 trabalho; 5-6 folga; 11 sem item; 12 folga
    itens = [_item(d, 1) for d in (1, 2, 3, 4, 7, 8, 9, 10)] + [_item(5, 2), _item(6, 2), _item(12, 2)]
    return itens


def _linhas_presenca():
    d = lambda n: date(2026, 12, n)  # noqa: E731
    return [(*linha, None) for linha in [  # última coluna: atualizado_em
        ("ZZTESTE", d(1), "PRESENTE", None, "Fulano"), ("ZZTESTE", d(2), "PRESENTE", None, "Fulano"), ("ZZTESTE", d(3), "PRESENTE", None, "Fulano"),
        ("ZZTESTE", d(4), "FALTA", "sem aviso", "Fulano"), ("ZZTESTE", d(5), "FOLGA", None, "Fulano"), ("ZZTESTE", d(7), "FALTA_JUSTIFICADA", None, "Fulano"),
        ("ZZTESTE", d(8), "PRESENTE", None, "Fulano"), ("ZZTESTE", d(9), "PRESENTE", None, "Automática (1º login)"),
        ("ZZTESTE", d(2).replace(month=11), "TURNOVER", None, "Fulano"),  # TO antigo: fora das contas
    ]]


def _regras(extra=None):
    base = [
        ("FROM dbo.usuarios u LEFT JOIN", [LINHA_OPERADOR]),
        ("FROM dbo.usuarios_operacoes WHERE id_usuario", [("ZZTESTE",)]),
        ("FROM dbo.usuarios_supervisores WHERE id_operador", [(1,)]),
        ("FROM dbo.wfm_escala_itens", _linhas_escala()),
        ("FROM dbo.wfm_calendario_especial", []),
        ("FROM dbo.wfm_presencas", lambda p: [r for r in _linhas_presenca() if p[1] <= r[1] <= p[2]]),  # o banco filtra pelo período
        ("FROM dbo.wfm_pausas", [("ZZTESTE", "DESCANSO", "10:00", 10), ("ZZTESTE", "REFEICAO", "12:00", 20)]),
        ("FROM dbo.wfm_trocas", [(2,)]),
        ("FROM dbo.operacoes WHERE chave IN", [("ZZTESTE", "ZZTESTE Brasil")]),
    ]
    return [*(extra or []), *base]


def _monitorias(_cursor, condicoes, params, com_respostas=True):
    assert "m.id_operador = ?" in condicoes and params[0] == 5 and com_respostas is False
    base = {"id_operador": 5, "anulada": False, "resultado": "", "status": "FINALIZADA", "pilares": {"conhecimento": {}, "encantamento": {}}, "nivel": "Bom"}
    return [{**base, "nota": 80.0}, {**base, "nota": 90.0}, {**base, "nota": 10.0, "anulada": True}]


def _repo(cursor, base=EquipesOperadorRepositoryMixin, **stubs):
    class Repo(base, EquipesFeriasRepositoryMixin):
        _conexao = None

        def _connect(self):
            self._conexao = Conexao(cursor)
            return self._conexao

        def _eqo_agora(self):
            return AGORA

        def _wfm_turnos_modelo(self, _cursor, _operacao):
            return TURNOS

        def _wfm_catalogo_personalizado(self, _cursor, _operacao):
            return {}

        _mon_linhas = staticmethod(_monitorias)
        _wfm_exigir_chave = staticmethod(WfmRepositoryMixin._wfm_exigir_chave)

    repo = Repo()
    for nome, fn in stubs.items():
        setattr(repo, nome, fn)
    return repo


def _user(perfil=ROLE_SUPERVISOR, perms=None, operacoes=("ZZTESTE",), id_usuario=1):
    todas = set(get_role_permissions(perfil)) if perms is None else set(perms)
    return SimpleNamespace(perfil=perfil, operacoes=list(operacoes), id_usuario=id_usuario, nome="Teste", username="teste", modulo_aberto="",
                           has_permission=lambda c: c in todas)


def _mon_stub(self_cursor_monitorias=_monitorias):
    return self_cursor_monitorias


# ---------------------------------------------------------------- resumo
def test_resumo_completo():
    cursor = Cursor(_regras())
    r = _repo(cursor).eqo_resumo(_user(), 5)
    assert r["operador"]["nome"] == "Ana ZZTESTE" and r["operador"]["equipe"] == "Verde" and r["operador"]["supervisor"] == "Rafael Costa"
    assert r["escala"]["chave"] == "ZZTESTE" and r["escala"]["nome"] == "ZZTESTE Brasil" and r["escala"]["dias_no_mes"] == 11 and r["escala"]["outras"] == []
    assert r["turno_hoje"]["horario"] == "08:00–14:20" and r["turno_hoje"]["situacao"] == "TRABALHO" and r["turno_hoje"]["codigo"] == "T1"
    # presença (60 dias): P 01,02,03,08,09 = 5; F 04 = 1; FJ 07 = 1; folga 05 = planejada; TO de novembro fora
    p = r["presenca"]
    assert (p["presencas"], p["faltas"], p["faltas_justificadas"], p["faltas_injustificadas"], p["ausencias_planejadas"]) == (5, 2, 1, 1, 1)
    assert p["absenteismo_pct"] == 28.6
    # horas: 5 presenças x 380 min líquidos (DESCANSO não é descontado)
    assert r["horas_mes"]["minutos"] == 1900 and r["horas_mes"]["hhmm"] == "31:40" and r["horas_mes"]["ano_mes"] == "2026-12"
    assert r["trocas_mes"] == {"ano_mes": "2026-12", "total": 2}
    assert r["monitoria"]["quantidade"] == 2 and r["monitoria"]["nota_media"] == 85.0 and r["monitoria"]["anuladas"] == 1
    # próximas marcas (10:30): pausa de 10:00 já passou; 12:00 é a próxima; saída 14:20
    assert r["proxima_pausa"] == "12:00" and r["proxima_saida"] == "14:20" and r["hoje"]["proxima_pausa"] == "12:00"
    assert [x["inicio"] for x in r["hoje"]["pausas"]] == ["10:00", "12:00"] and r["hoje"]["pausas"][1]["rotulo"] == "Refeição"
    # 7 dias contando hoje (09/12 a 15/12)
    dias = r["proximos_dias"]
    assert [d["data"] for d in dias][0] == "2026-12-09" and len(dias) == 7
    assert [d["situacao"] for d in dias] == ["TRABALHO", "TRABALHO", "SEM_ESCALA", "FOLGA", "SEM_ESCALA", "SEM_ESCALA", "SEM_ESCALA"]
    assert dias[1]["horario"] == "08:00–14:20" and dias[3]["horario"] is None
    # histórico paginado: mais recente primeiro, com sigla/rótulo
    h = r["historico_presenca"]
    assert h["total"] == 9 and h["pagina"] == 1 and h["limite"] == 10 and h["itens"][0]["data"] == "2026-12-09" and h["itens"][0]["sigla"] == "P"
    assert r["acoes"]["atribuir_ferias"] and r["acoes"]["exportar"] and r["acoes"]["transferir_equipe"]
    assert len(r["calculo"]) >= 4
    assert cursor.sqls("FROM dbo.usuarios u LEFT JOIN") and not cursor.sqls("INSERT") and not cursor.sqls("UPDATE")  # só leitura


def test_resumo_nao_faz_consulta_por_operador_em_laco():
    cursor = Cursor(_regras())
    _repo(cursor).eqo_resumo(_user(), 5)
    # presença, escala e pausas: UMA consulta cada, mesmo com 9 lançamentos e 11 dias de escala
    assert len(cursor.sqls("FROM dbo.wfm_presencas")) == 1
    assert len(cursor.sqls("FROM dbo.wfm_escala_itens")) == 1
    assert len(cursor.sqls("FROM dbo.wfm_pausas")) == 1
    assert len(cursor.chamadas) <= 14


def test_resumo_pagina_e_limite():
    h = _repo(Cursor(_regras())).eqo_resumo(_user(), 5, pagina=2, limite=4)["historico_presenca"]
    assert (h["pagina"], h["limite"], h["total"], h["paginas"]) == (2, 4, 9, 3) and len(h["itens"]) == 4


def test_observacao_do_historico_so_para_quem_edita_escala():
    com = _repo(Cursor(_regras())).eqo_resumo(_user(), 5, limite=100)["historico_presenca"]["itens"]
    sem = _repo(Cursor(_regras())).eqo_resumo(_user(perms={"equipes.controle.visualizar"}), 5, limite=100)["historico_presenca"]["itens"]
    assert [i["observacao"] for i in com if i["data"] == "2026-12-04"] == ["sem aviso"]
    assert all("observacao" in i and i["observacao"] is None for i in sem)  # chave mantida, valor null
    assert all("lancado_por" not in i for i in com + sem)
    solo = _repo(Cursor(_regras())).eqo_historico(_user(perms={"equipes.controle.visualizar"}), 5)["itens"]
    assert all(i["observacao"] is None for i in solo)


def test_historico_isolado():
    h = _repo(Cursor(_regras())).eqo_historico(_user(), 5, pagina=1, limite=3)
    assert h["total"] == 9 and len(h["itens"]) == 3


def test_resumo_sem_monitoria_para_quem_nao_consulta_e_flag_do_historico():
    perms = set(get_role_permissions(ROLE_SUPERVISOR)) - {"monitoria.visualizar"}
    r = _repo(Cursor(_regras())).eqo_resumo(_user(perms=perms), 5)
    assert r["monitoria"] is None
    # flag: precisa da chave do relatório E da permissão de base (monitoria.relatorios)
    com = _repo(Cursor(_regras())).eqo_resumo(_user(perms={"relhub.monitoria.historico", "monitoria.relatorios", "monitoria.visualizar"}), 5)
    so_chave = _repo(Cursor(_regras())).eqo_resumo(_user(perms={"relhub.monitoria.historico", "monitoria.visualizar"}), 5)
    assert com["pode_ver_historico_monitoria"] is True and so_chave["pode_ver_historico_monitoria"] is False


def test_resumo_hoje_folga_ferias_ou_sem_escala_sem_marcas():
    itens = [i for i in _linhas_escala() if i[1] != HOJE] + [_item(9, 3)]  # hoje = férias
    r = _repo(Cursor(_regras([("FROM dbo.wfm_escala_itens", itens)]))).eqo_resumo(_user(), 5)
    assert r["turno_hoje"]["situacao"] == "FERIAS" and r["proxima_pausa"] is None and r["proxima_saida"] is None
    vazio = _repo(Cursor(_regras([("FROM dbo.wfm_escala_itens", [])]))).eqo_resumo(_user(), 5)
    assert vazio["escala"]["dias_no_mes"] == 0 and vazio["turno_hoje"]["situacao"] == "SEM_ESCALA" and all(d["situacao"] == "SEM_ESCALA" for d in vazio["proximos_dias"])


def test_resumo_turno_encerrado_sem_proxima_saida():
    class Tarde(EquipesOperadorRepositoryMixin):
        pass

    cursor = Cursor(_regras())
    repo = _repo(cursor)
    repo._eqo_agora = lambda: datetime(2026, 12, 9, 16, 0)
    r = repo.eqo_resumo(_user(), 5)
    assert r["proxima_saida"] is None and r["proxima_pausa"] is None and r["hoje"]["turno_encerrado"] is True


def test_resumo_escala_principal_e_outras():
    itens = _linhas_escala() + [_item(d, 1, "ZZTESTE::NOITE") for d in (14, 15)]
    cursor = Cursor(_regras([("FROM dbo.wfm_escala_itens", itens), ("FROM dbo.operacoes WHERE chave IN", [("ZZTESTE", "ZZTESTE Brasil")]),
                             ("FROM dbo.wfm_tipos_escala", [("ZZTESTE::NOITE", "Noite")])]))
    e = _repo(cursor).eqo_resumo(_user(), 5)["escala"]
    assert e["chave"] == "ZZTESTE" and e["outras"] == [{"chave": "ZZTESTE::NOITE", "nome": "ZZTESTE Brasil · Noite", "dias_no_mes": 2}]


# ---------------------------------------------------------------- escopo
def test_operador_nunca_consulta():
    with pytest.raises(HTTPException) as e:
        _repo(Cursor(_regras())).eqo_resumo(_user(ROLE_OPERATOR, id_usuario=5), 5)
    assert e.value.status_code == 403


def test_supervisor_so_da_propria_equipe():
    regras = _regras([("FROM dbo.usuarios_supervisores WHERE id_operador", [])])
    with pytest.raises(HTTPException) as e:
        _repo(Cursor(regras)).eqo_resumo(_user(), 5)
    assert e.value.status_code == 403 and "equipe" in e.value.detail


def test_fora_das_operacoes_do_usuario_403():
    with pytest.raises(HTTPException) as e:
        _repo(Cursor(_regras())).eqo_resumo(_user(ROLE_CONTROL_DESK, operacoes=("OUTRA",)), 5)
    assert e.value.status_code == 403
    # Gestor e Administrador veem todas as operações (alcance 'todos')
    assert _repo(Cursor(_regras())).eqo_resumo(_user(ROLE_MANAGER, operacoes=()), 5)["operador"]["id_usuario"] == 5
    assert _repo(Cursor(_regras())).eqo_resumo(_user(ROLE_ADMIN, operacoes=()), 5)["operador"]["id_usuario"] == 5


def test_alvo_que_nao_e_operador_ou_inexistente_404():
    for linhas in ([], [(9, "Rui", "ZZTESTE", ROLE_SUPERVISOR, "Ativo", None, "", "", "")]):
        with pytest.raises(HTTPException) as e:
            _repo(Cursor(_regras([("FROM dbo.usuarios u LEFT JOIN", linhas)]))).eqo_resumo(_user(), 9)
        assert e.value.status_code == 404


# ---------------------------------------------------------------- exportação
def test_exportar_csv_presenca_com_sem_lancamento():
    csv = _repo(Cursor(_regras())).eqo_exportar_presenca(_user(), 5, "2026-12-01", "2026-12-09", "csv")
    conteudo, nome, mime = csv
    texto = conteudo.decode("utf-8-sig")
    linhas = texto.strip().split("\r\n")
    assert linhas[0] == "Data;Dia;Turno;Horário;Status;Sigla;Categoria de cálculo;Horas (se presente)"
    assert "sem aviso" not in texto and "Fulano" not in texto and "Automática" not in texto  # observação e quem lançou não são exportados
    assert "04/12/2026;Sex;T1;08:00–14:20;Falta;F;Falta;" in texto
    assert "01/12/2026;Ter;T1;08:00–14:20;Presente;P;Presente (conta como presença);6.33" in texto
    assert "05/12/2026;Sáb;FOLGA;;Folga;FL;Ausência planejada (como folga/férias);" in texto
    assert mime.startswith("text/csv") and nome.endswith(".csv") and "presenca-operador-5" in nome
    assert len(linhas) == 1 + 8  # 8 dias de 1 a 9/12 com lançamento neste período (TO de novembro fica de fora)


def test_exportar_inclui_dia_de_trabalho_sem_lancamento():
    regras = _regras([("FROM dbo.wfm_presencas", [])])
    texto = _repo(Cursor(regras)).eqo_exportar_presenca(_user(), 5, "2026-12-01", "2026-12-09", "csv")[0].decode("utf-8-sig")
    assert texto.count("Sem lançamento") == 7  # dias 1,2,3,4,7,8,9 (folgas e dias futuros ficam de fora)


@pytest.mark.parametrize("formato", ["xlsx", "pdf"])
def test_exportar_xlsx_e_pdf(formato):
    conteudo, nome, mime = _repo(Cursor(_regras())).eqo_exportar_presenca(_user(), 5, "2026-12-01", "2026-12-09", formato)
    assert (conteudo[:2] == b"PK") if formato == "xlsx" else conteudo.startswith(b"%PDF")
    assert nome.endswith(f".{formato}") and mime


@pytest.mark.parametrize(
    ("ini", "fim", "formato", "trecho"),
    [("2026-12-10", "2026-12-01", "csv", "anterior"), ("2025-01-01", "2026-12-01", "csv", "máximo"), ("x", "2026-12-01", "csv", "inválido"),
     ("2026-12-01", "2026-12-09", "doc", "Formato")],
)
def test_exportar_valida_periodo_e_formato_antes_do_banco(ini, fim, formato, trecho):
    class Sem(EquipesOperadorRepositoryMixin):
        def _connect(self):
            raise AssertionError("não devia abrir conexão")

    with pytest.raises(HTTPException) as e:
        Sem().eqo_exportar_presenca(_user(), 5, ini, fim, formato)
    assert e.value.status_code == 400 and trecho in e.value.detail


def test_exportar_respeita_escopo():
    regras = _regras([("FROM dbo.usuarios_supervisores WHERE id_operador", [])])
    with pytest.raises(HTTPException) as e:
        _repo(Cursor(regras)).eqo_exportar_presenca(_user(), 5, "2026-12-01", "2026-12-09", "csv")
    assert e.value.status_code == 403


# ---------------------------------------------------------------- férias
def _stubs_ferias(cab=None, herdado=(), todos=(5,), turno_ferias=((3, "FER"),), edicao_negada=False):
    chamadas = {"audit": [], "invalidar": []}

    def exigir_op(_c, _u, operacao, **kw):
        assert kw.get("escrita") is True and kw.get("escala") is True
        return operacao

    def cabecalho(_c, _o, ano_mes, criar=False):
        base = {"versao_publicada": 0, "fechada": False, "aprovacao": {"estado": "RASCUNHO"}}
        return (cab or {}).get(ano_mes, base)

    def edicao(*_a):
        if edicao_negada:
            raise HTTPException(status_code=403, detail="Você não pode alterar este operador (fora da sua equipe/escopo ou conflito de interesse).")

    stubs = {
        "_wfm_exigir_operacao": exigir_op, "_wfm_cabecalho": cabecalho, "_wfm_exigir_edicao_do_operador": edicao,
        "_wfm_todos_operadores": lambda _c, _o: [{"id_usuario": i, "nome": "x"} for i in todos],
        "_wfm_turnover_herdado": lambda *_a: set(herdado),
        "_wfm_invalidar_trocas": lambda *_a: chamadas["invalidar"].append(_a[3:]),
        "wfm_audit": lambda _c, _u, **kw: chamadas["audit"].append(kw),
    }
    return stubs, chamadas, turno_ferias


def _cursor_ferias(turno_ferias=((3, "FER"),), itens=None, presencas=None, outras=None):
    return Cursor([
        ("FROM dbo.usuarios u LEFT JOIN", [LINHA_OPERADOR]),
        ("FROM dbo.usuarios_operacoes WHERE id_usuario", [("ZZTESTE",)]),
        ("FROM dbo.usuarios_supervisores WHERE id_operador", [(1,)]),
        ("SELECT operacao, COUNT(*) FROM dbo.wfm_escala_itens", [("ZZTESTE", 10)]),
        ("FROM dbo.wfm_turnos", list(turno_ferias)),
        ("FROM dbo.wfm_presencas", [(*linha, None) for linha in presencas or []]),  # + atualizado_em
        ("SELECT id_item, data, id_turno FROM dbo.wfm_escala_itens", itens or []),
        ("JOIN dbo.wfm_turnos t", outras or []),
    ])


def test_ferias_cria_itens_substitui_e_lanca_presenca():
    stubs, ch, _ = _stubs_ferias()
    itens = [(100, date(2026, 12, 14), 1), (101, date(2026, 12, 15), 3)]  # 14 = trabalho (substitui); 15 já é férias
    cursor = _cursor_ferias(itens=itens, presencas=[("ZZTESTE", date(2026, 12, 16), "FOLGA", None, "x")])
    repo = _repo(cursor, **stubs)
    r = repo.eqo_atribuir_ferias(_user(), 5, "2026-12-14", "2026-12-18")  # 14,15,16,17
    assert r["success"] and r["dias"] == 4 and r["turno"] == "FER" and r["operacao"] == "ZZTESTE"
    assert (r["dias_escala_criados"], r["dias_escala_substituidos"]) == (2, 1)  # 16 e 17 novos; 14 trocado; 15 inalterado
    assert len(cursor.sqls("INSERT INTO dbo.wfm_escala_itens")) == 2 and len(cursor.sqls("UPDATE dbo.wfm_escala_itens")) == 1
    assert len(cursor.sqls("IF EXISTS (SELECT 1 FROM dbo.wfm_presencas")) == 4  # presença FERIAS nos 4 dias (15 já existia como férias na escala, não na presença)
    assert r["presencas_ferias"] == 4
    assert len(ch["audit"]) == 1 and ch["audit"][0]["acao"] == "atribuir_ferias"
    assert ch["audit"][0]["antes"]["dias_substituidos"] == [{"data": "2026-12-14", "codigo": "T1"}]
    assert ch["audit"][0]["antes"]["presencas_convertidas"] == [{"data": "2026-12-16", "status": "FOLGA", "lancado_por": "x"}]  # status e autor originais
    sql_presenca = cursor.sqls("IF EXISTS (SELECT 1 FROM dbo.wfm_presencas")[0]
    assert "WITH (UPDLOCK, HOLDLOCK)" in sql_presenca[0] and "status IN (?, ?, ?)" in sql_presenca[0]
    assert sql_presenca[1][9:12] == ("FOLGA", "DAY_OFF", "FOLGA_COMP_BH") and len(sql_presenca[1]) == 18
    assert len(ch["invalidar"]) == 3  # só os dias que mudaram a escala
    assert cursor.sqls("UPDATE dbo.wfm_escalas SET atualizado_em") and cursor.sqls("FROM dbo.wfm_turnos")[0][1][1] == "FERIAS"


@pytest.mark.parametrize("status_dia", ["FOLGA", "DAY_OFF", "FOLGA_COMP_BH"])
def test_ferias_converte_folga_do_e_fb(status_dia):
    stubs, ch, _ = _stubs_ferias()
    cursor = _cursor_ferias(presencas=[("ZZTESTE", date(2026, 12, 15), status_dia, None, "Fulano")])
    assert _repo(cursor, **stubs).eqo_atribuir_ferias(_user(), 5, "2026-12-14", "2026-12-18")["success"]
    assert ch["audit"][0]["antes"]["presencas_convertidas"][0]["status"] == status_dia


def test_ferias_erro_faz_rollback():
    stubs, _, _ = _stubs_ferias(herdado={(5, date(2026, 12, 15))})
    repo = _repo(_cursor_ferias(), **stubs)
    rodou = []
    with pytest.raises(HTTPException):
        repo.eqo_atribuir_ferias(_user(), 5, "2026-12-14", "2026-12-18")
    assert repo._conexao.commits == 0 and repo._conexao.fechada
    repo2 = _repo(_cursor_ferias(), **{**stubs, "wfm_audit": lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError("boom")), "_wfm_turnover_herdado": lambda *_a: set()})
    repo2._connect = lambda: (rodou.append(1), setattr(repo2, "_conexao", Conexao(repo2_cursor)), repo2._conexao)[2]
    repo2_cursor = _cursor_ferias()
    with pytest.raises(RuntimeError):
        repo2.eqo_atribuir_ferias(_user(), 5, "2026-12-14", "2026-12-18")
    assert repo2._conexao.commits == 0 and repo2._conexao.rollbacks == 1


def test_ferias_commit_unico_e_atravessa_meses_com_auditoria_por_mes():
    stubs, ch, _ = _stubs_ferias()
    repo = _repo(_cursor_ferias(), **stubs)
    r = repo.eqo_atribuir_ferias(_user(), 5, "2026-12-30", "2027-01-03")
    assert r["dias"] == 4 and [a["depois"]["dias"] for a in ch["audit"]] == [["2026-12-30", "2026-12-31"], ["2027-01-01", "2027-01-02"]]
    assert repo._conexao.commits == 1 and repo._conexao.fechada


def test_ferias_sem_turno_de_ferias_orienta_cadastro_e_nao_grava():
    stubs, _, _ = _stubs_ferias()
    cursor = _cursor_ferias(turno_ferias=())
    with pytest.raises(HTTPException) as e:
        _repo(cursor, **stubs).eqo_atribuir_ferias(_user(), 5, "2026-12-14", "2026-12-18")
    assert e.value.status_code == 422 and "Cadastre" in e.value.detail and "Férias" in e.value.detail
    assert not cursor.sqls("INSERT") and not cursor.sqls("UPDATE")


def test_ferias_turno_informado_precisa_ser_de_ferias():
    stubs, _, _ = _stubs_ferias()
    with pytest.raises(HTTPException) as e:
        _repo(_cursor_ferias(), **stubs).eqo_atribuir_ferias(_user(), 5, "2026-12-14", "2026-12-18", id_turno=99)
    assert e.value.status_code == 422


def test_ferias_periodo_fechado_exige_permissao_e_justificativa():
    stubs, _, _ = _stubs_ferias(cab={"2026-12": {"versao_publicada": 1, "fechada": True, "aprovacao": {"estado": "RASCUNHO"}}})
    perms = set(get_role_permissions(ROLE_SUPERVISOR)) - {"wfm.escala.corrigir_fechada"}
    with pytest.raises(HTTPException) as e:
        _repo(_cursor_ferias(), **stubs).eqo_atribuir_ferias(_user(perms=perms), 5, "2026-12-14", "2026-12-18")
    assert e.value.status_code == 403 and "fechado" in e.value.detail
    com = _user(perms=perms | {"wfm.escala.corrigir_fechada"})
    with pytest.raises(HTTPException) as e:
        _repo(_cursor_ferias(), **stubs).eqo_atribuir_ferias(com, 5, "2026-12-14", "2026-12-18")
    assert e.value.status_code == 422 and "justificativa" in e.value.detail
    assert _repo(_cursor_ferias(), **stubs).eqo_atribuir_ferias(com, 5, "2026-12-14", "2026-12-18", justificativa="Correção")["success"]


def test_ferias_escala_em_aprovacao_409():
    stubs, _, _ = _stubs_ferias(cab={"2026-12": {"versao_publicada": 0, "fechada": False, "aprovacao": {"estado": "EM_APROVACAO"}}})
    cursor = _cursor_ferias()
    with pytest.raises(HTTPException) as e:
        _repo(cursor, **stubs).eqo_atribuir_ferias(_user(), 5, "2026-12-14", "2026-12-18")
    assert e.value.status_code == 409 and "aprovação" in e.value.detail and not cursor.sqls("INSERT")


def test_ferias_escala_publicada_avisa_republicar():
    stubs, _, _ = _stubs_ferias(cab={"2026-12": {"versao_publicada": 2, "fechada": False, "aprovacao": {"estado": "PUBLICADA"}}})
    r = _repo(_cursor_ferias(), **stubs).eqo_atribuir_ferias(_user(), 5, "2026-12-14", "2026-12-18")
    assert r["meses_publicados"] == ["2026-12"] and "nova publicação" in r["observacao"]


@pytest.mark.parametrize("status_dia", ["PRESENTE", "FALTA", "ATESTADO", "TURNOVER", "AFASTAMENTO_INSS", "LICENCA_PERS"])  # só folga/DO/FB convertem
def test_ferias_conflito_com_presenca_lancada_409_sem_gravar(status_dia):
    stubs, _, _ = _stubs_ferias()
    cursor = _cursor_ferias(presencas=[("ZZTESTE", date(2026, 12, 15), status_dia, None, "x")])
    with pytest.raises(HTTPException) as e:
        _repo(cursor, **stubs).eqo_atribuir_ferias(_user(), 5, "2026-12-14", "2026-12-18")
    assert e.value.status_code == 409 and "15/12/2026" in e.value.detail
    assert not cursor.sqls("INSERT") and not cursor.sqls("UPDATE dbo.wfm_escala_itens")


def test_ferias_operador_desligado_409():
    stubs, _, _ = _stubs_ferias(herdado={(5, date(2026, 12, 15))})
    with pytest.raises(HTTPException) as e:
        _repo(_cursor_ferias(), **stubs).eqo_atribuir_ferias(_user(), 5, "2026-12-14", "2026-12-18")
    assert e.value.status_code == 409 and "desligado" in e.value.detail


def test_ferias_avisa_trabalho_em_outra_escala_sem_bloquear():
    stubs, _, _ = _stubs_ferias()
    r = _repo(_cursor_ferias(outras=[("ZZTESTE::NOITE", 2)]), **stubs).eqo_atribuir_ferias(_user(), 5, "2026-12-14", "2026-12-18")
    assert r["success"] and "ZZTESTE::NOITE" in r["avisos"][0]


def test_ferias_escopo_e_participacao():
    stubs, _, _ = _stubs_ferias(edicao_negada=True)
    with pytest.raises(HTTPException) as e:
        _repo(_cursor_ferias(), **stubs).eqo_atribuir_ferias(_user(), 5, "2026-12-14", "2026-12-18")
    assert e.value.status_code == 403
    stubs, _, _ = _stubs_ferias(todos=(77,))
    with pytest.raises(HTTPException) as e:
        _repo(_cursor_ferias(), **stubs).eqo_atribuir_ferias(_user(), 5, "2026-12-14", "2026-12-18")
    assert e.value.status_code == 409
    # supervisor fora da equipe: barrado na leitura do escopo, antes de qualquer gravação
    sem_equipe = Cursor([("FROM dbo.usuarios u LEFT JOIN", [LINHA_OPERADOR]), ("FROM dbo.usuarios_operacoes WHERE id_usuario", [("ZZTESTE",)])])
    with pytest.raises(HTTPException) as e:
        _repo(sem_equipe, **_stubs_ferias()[0]).eqo_atribuir_ferias(_user(), 5, "2026-12-14", "2026-12-18")
    assert e.value.status_code == 403 and not sem_equipe.sqls("INSERT")


def test_ferias_exige_permissao_e_datas_validas_antes_do_banco():
    class Sem(EquipesFeriasRepositoryMixin, EquipesOperadorRepositoryMixin):
        def _connect(self):
            raise AssertionError("não devia abrir conexão")

        @staticmethod
        def _wfm_exigir_chave(user, *chaves):
            if not any(user.has_permission(c) for c in chaves):
                raise HTTPException(status_code=403, detail="Seu perfil não tem permissão para esta ação.")

    with pytest.raises(HTTPException) as e:
        Sem().eqo_atribuir_ferias(_user(perms=set()), 5, "2026-12-14", "2026-12-18")
    assert e.value.status_code == 403
    for saida, volta, codigo in [("2026-12-14", "2026-12-14", 422), ("2026-12-14", "2026-12-10", 422), ("x", "2026-12-18", 400), ("2026-01-01", "2026-12-18", 422)]:
        with pytest.raises(HTTPException) as e:
            Sem().eqo_atribuir_ferias(_user(), 5, saida, volta)
        assert e.value.status_code == codigo


def test_ferias_sem_escala_definida_pede_a_escala():
    stubs, _, _ = _stubs_ferias()
    cursor = _cursor_ferias()
    cursor.regras.insert(0, ("SELECT operacao, COUNT(*) FROM dbo.wfm_escala_itens", []))
    cursor.regras.insert(1, ("FROM dbo.usuarios_operacoes WHERE id_usuario", [("A",), ("B",)]))
    with pytest.raises(HTTPException) as e:
        _repo(cursor, **stubs).eqo_atribuir_ferias(_user(operacoes=("A", "B")), 5, "2026-12-14", "2026-12-18")
    assert e.value.status_code == 422 and "escala" in e.value.detail


# ---------------------------------------------------------------- rotas, permissões e reaproveitamento
def test_rotas_registradas_e_permissoes_padrao():
    from rh_api.main import app

    caminhos = {(m, r.path) for r in app.routes for m in getattr(r, "methods", set())}
    for item in [("GET", "/equipes/operadores/{id_operador}/resumo"), ("GET", "/equipes/operacoes/{operacao}/supervisores"), ("GET", "/equipes/operadores/{id_operador}/presencas"),
                 ("GET", "/equipes/operadores/{id_operador}/presencas/exportar"), ("POST", "/equipes/operadores/{id_operador}/ferias"),
                 ("POST", "/equipes-admin/mover"), ("POST", "/equipes/operadores/{id_operador}/remover"),
                 ("POST", "/monitoria/usuarios/{id_usuario}/transferir-operacao")]:
        assert item in caminhos
    sup = get_role_permissions(ROLE_SUPERVISOR)
    assert {"equipes.controle.visualizar", "equipes.exportar", "wfm.escala.editar", "equipes.mover", "equipes.membros.editar"} <= set(sup)
    assert not {"equipes.controle.visualizar", "equipes.exportar", "wfm.escala.editar"} & set(get_role_permissions(ROLE_OPERATOR))


def test_transferir_operacao_supervisor_so_da_propria_equipe():
    from rh_api.repositories.monitoria_org import MonitoriaOrgRepositoryMixin

    cursor = Cursor([("SELECT perfil_id, nome, status FROM dbo.usuarios", [(ROLE_OPERATOR, "Ana", "Ativo")]), ("FROM dbo.usuarios_supervisores", [])])

    class Repo(MonitoriaOrgRepositoryMixin):
        def _connect(self):
            return Conexao(cursor)

        @staticmethod
        def _mon_exigir_operacao_no_escopo(user, operacao):
            return None

        def _mon_exigir_operacao_ativa(self, cursor, chave):
            return None

    with pytest.raises(HTTPException) as e:
        Repo().mon_transferir_operacao(_user(operacoes=("A", "B")), 5, origem="A", destino="B", supervisores=[2])
    assert e.value.status_code == 403 and "equipe" in e.value.detail
    assert not cursor.sqls("DELETE") and not cursor.sqls("INSERT")


# ---------------------------------------------------------------- supervisores do destino (Mudar de operação)
def _repo_supervisores(linhas):
    from rh_api.repositories.equipes_controle import EquipesControleRepositoryMixin as Base

    cursor = Cursor([("FROM dbo.usuarios_operacoes b", linhas)])
    cursor.description = [(c,) for c in ("id_usuario", "nome", "sobrenome", "perfil_id")]

    class Repo(Base):
        def _connect(self):
            return Conexao(cursor)

    return Repo(), cursor


def test_supervisores_da_operacao_so_ativos_supervisores_e_dentro_do_escopo():
    repo, cursor = _repo_supervisores([(9, "Rafael", "Costa", ROLE_SUPERVISOR), (3, "Ana", "Lima", ROLE_SUPERVISOR), (4, "Beto", "Dias", ROLE_OPERATOR)])
    itens = repo.eq_supervisores_operacao(_user(operacoes=("ZZTESTE", "OUTRA")), "OUTRA")
    assert [i["id_usuario"] for i in itens] == [3, 9]  # operador fora, ordem por nome
    sql, params = cursor.sqls("usuarios_operacoes")[0]
    assert "ISNULL(u.status, 'Ativo') = 'Ativo'" in sql and params == ("OUTRA",)


def test_supervisores_da_operacao_fora_do_escopo_nao_consulta_o_banco():
    repo, cursor = _repo_supervisores([])
    with pytest.raises(HTTPException) as e:
        repo.eq_supervisores_operacao(_user(operacoes=("ZZTESTE",)), "OUTRA")
    assert e.value.status_code == 403 and not cursor.chamadas

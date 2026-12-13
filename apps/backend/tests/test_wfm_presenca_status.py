"""V078 do WFM: status de presença TO (Turnover) e INSS, status personalizados por operação e a permissão para cadastrá-los.

Sem SQL Server: as regras puras são testadas direto e o repositório com um cursor falso (que só responde o que cada teste
prepara e grava o SQL executado).
"""

from __future__ import annotations

import os
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("RH_SESSION_SECRET_KEY", "teste")

import pytest
from fastapi import HTTPException

from rh_api.rbac import (
    PERMISSOES_WFM_V078,
    ROLE_ADMIN,
    ROLE_ANALISTA_TI,
    ROLE_CONTROL_DESK,
    ROLE_MANAGER,
    ROLE_OPERATOR,
    ROLE_PERMISSIONS,
    ROLE_SUPERVISOR,
)
from rh_api.repositories.diario import DiarioRepositoryMixin
from rh_api.repositories.wfm import WfmRepositoryMixin
from rh_api.repositories.wfm_escala import STATUS_PRESENCA
from rh_api.repositories.wfm_presenca_status import WfmPresencaStatusRepositoryMixin
from rh_api.repositories.wfm_schema_v078 import render_migration_sql, render_rollback_sql, schema_statements
from rh_api.services import diario_regras as regras
from rh_api.services import wfm_presenca_status as ps

MIGRATIONS = Path(__file__).resolve().parents[3] / "infra" / "sql" / "migrations"
CHAVE = "wfm.presenca_status.editar"


# ------------------------------------------------------------------ status de sistema (TO e INSS)
def test_to_e_inss_sao_status_de_sistema_com_sigla_e_rotulo():
    assert ps.SIGLA_SISTEMA["TURNOVER"] == "TO" and ps.ROTULO_SISTEMA["TURNOVER"] == "Turnover"
    assert ps.SIGLA_SISTEMA["AFASTAMENTO_INSS"] == "INSS" and ps.ROTULO_SISTEMA["AFASTAMENTO_INSS"] == "Afastamento INSS"
    assert {"TURNOVER", "AFASTAMENTO_INSS"} <= set(STATUS_PRESENCA)
    assert all(len(c) <= 20 for c in STATUS_PRESENCA)  # wfm_presencas.status NVARCHAR(20)
    assert len(STATUS_PRESENCA) == 11  # os 9 de antes + TO + INSS, nenhum perdido
    assert all(len(s) <= ps.MAX_SIGLA for s in ps.SIGLA_SISTEMA.values())


def test_to_fica_fora_do_abs_e_dos_escalados():
    base = regras.abs_da_presenca(["PRESENTE", "PRESENTE", "FALTA"])
    com_to = regras.abs_da_presenca(["PRESENTE", "PRESENTE", "FALTA", "TURNOVER", "TURNOVER"])
    assert com_to == base  # TO não muda nada: nem escalados, nem ABS, nem nenhum grupo
    assert com_to["escalados"] == 3 and com_to["abs"] == pytest.approx(33.3)


def test_inss_e_ausencia_planejada_como_ferias():
    r = regras.abs_da_presenca(["PRESENTE", "FALTA", "AFASTAMENTO_INSS"])
    assert r["ferias"] == 1 and r["faltas"] == 1 and r["escalados"] == 2  # não é falta e não entra nos escalados
    assert r["abs"] == 50.0
    assert ps.categoria_de("AFASTAMENTO_INSS") == ps.CATEGORIA_AUSENCIA_PLANEJADA == ps.categoria_de("FERIAS")


def test_personalizado_entra_no_calculo_pela_categoria():
    mapa = {"LIC_MAT": ps.CATEGORIA_AUSENCIA_PLANEJADA, "DESLIG": ps.CATEGORIA_FORA_CALCULO, "HOME": ps.CATEGORIA_PRESENTE,
            "SUSP": ps.CATEGORIA_FALTA, "DECL": ps.CATEGORIA_JUSTIFICADA}
    assert [ps.canonico(c, mapa) for c in ("LIC_MAT", "DESLIG", "HOME", "SUSP", "DECL")] == ["FOLGA", "TURNOVER", "PRESENTE", "FALTA", "FALTA_JUSTIFICADA"]
    assert ps.canonico("PRESENTE", mapa) == "PRESENTE" and ps.canonico("XYZ", mapa) == "XYZ"  # desconhecido não vira nada
    assert ps.fora_do_calculo("DESLIG", mapa) and ps.fora_do_calculo("TURNOVER") and not ps.fora_do_calculo("FALTA", mapa)
    # sem o mapa da operação (outra operação), o código não tem categoria e não conta
    assert ps.categoria_de("DESLIG") is None


# ------------------------------------------------------------------ validação do cadastro
def test_validar_personalizado_normaliza_e_recusa_os_de_sistema():
    ok = ps.validar_personalizado({"rotulo": "Licença maternidade", "sigla": "lm", "categoria": "ausencia_planejada"}, novo=True)
    assert ok == {"codigo": "LICENCA_MATERNIDADE", "sigla": "LM", "rotulo": "Licença maternidade", "categoria": "AUSENCIA_PLANEJADA", "ativo": True}
    with pytest.raises(ValueError):  # código de sistema
        ps.validar_personalizado({"codigo": "turnover", "rotulo": "X", "sigla": "XX", "categoria": "FALTA"}, novo=True)
    with pytest.raises(ValueError):  # sigla de sistema
        ps.validar_personalizado({"rotulo": "Outro", "sigla": "TO", "categoria": "FALTA"}, novo=True)
    with pytest.raises(ValueError):  # sigla longa demais para a grade
        ps.validar_personalizado({"rotulo": "Outro", "sigla": "ABCDE", "categoria": "FALTA"}, novo=True)
    with pytest.raises(ValueError):  # categoria desconhecida
        ps.validar_personalizado({"rotulo": "Outro", "sigla": "OU", "categoria": "QUALQUER"}, novo=True)
    assert len(ps.normalizar_codigo("a" * 40)) == 20


# ------------------------------------------------------------------ permissão e migration
def test_permissao_nova_e_perfis_padrao():
    assert [p[0] for p in PERMISSOES_WFM_V078] == [CHAVE]
    for papel in (ROLE_ADMIN, ROLE_SUPERVISOR, ROLE_CONTROL_DESK):
        assert CHAVE in ROLE_PERMISSIONS[papel], papel
    for papel in (ROLE_OPERATOR, ROLE_MANAGER, ROLE_ANALISTA_TI):  # TI: regra D-10 (sem permissão nova de Operação)
        assert CHAVE not in ROLE_PERMISSIONS.get(papel, set()), papel


def test_migration_v078_e_gerada_do_mesmo_ddl_e_e_aditiva():
    assert (MIGRATIONS / "V078__wfm_status_presenca.sql").read_text(encoding="utf-8") == render_migration_sql()
    assert (MIGRATIONS / "V078__wfm_status_presenca.rollback.sql").read_text(encoding="utf-8") == render_rollback_sql()
    sql = render_migration_sql()
    assert all(ord(c) < 128 for c in sql)
    assert "DROP " not in sql.upper() and "DELETE" not in sql.upper()
    assert not any("WFM_PRESENCAS" in s.upper() for s in schema_statements())  # não toca nos lançamentos (histórico)
    assert all(s.lstrip().startswith("IF ") for s in schema_statements())


# ------------------------------------------------------------------ repositório com cursor falso
class _Cursor:
    def __init__(self, respostas: list[tuple[str, object]]):
        self.respostas = respostas  # (trecho do SQL, resposta do fetchone/fetchall)
        self.executados: list[tuple[str, tuple]] = []
        self._ultima = None
        self.connection = SimpleNamespace(commit=lambda: None)
        self.rowcount = 1

    def execute(self, sql, params=()):
        self.executados.append((sql, tuple(params)))
        self._ultima = next((r for trecho, r in self.respostas if trecho in sql), None)
        return self

    def fetchone(self):
        r = self._ultima
        return r[0] if isinstance(r, list) and r else (None if isinstance(r, list) else r)

    def fetchall(self):
        r = self._ultima
        return r if isinstance(r, list) else ([] if r is None else [r])


class _Conn:
    def __init__(self, cursor):
        self.c = cursor
        self.commits = 0

    def cursor(self):
        return self.c

    def commit(self):
        self.commits += 1

    def close(self):
        pass


class _Repo(WfmPresencaStatusRepositoryMixin, WfmRepositoryMixin, DiarioRepositoryMixin):
    _wfm_v078_ok = True

    def __init__(self, cursor):
        self.conn = _Conn(cursor)

    def _connect(self):
        return self.conn


def _usuario(perms=(CHAVE,), perfil=ROLE_SUPERVISOR, operacoes=("OPA",)):
    return SimpleNamespace(id_usuario=7, nome="Sup Teste", username="sup", perfil=perfil, operacoes=list(operacoes),
                           modulo_aberto="", has_permission=lambda c: c in perms)


def _repo_com_operacao(cursor):
    repo = _Repo(cursor)
    repo._wfm_exigir_operacao = lambda cur, user, op, **kw: op  # escopo já validado nos testes próprios
    return repo


def _status(exc_info) -> int:
    return exc_info.value.status_code


def test_sem_permissao_nao_cria_nem_exclui():
    repo = _Repo(_Cursor([]))
    user = _usuario(perms=("wfm.cadastros.editar",))
    with pytest.raises(HTTPException) as e:
        repo.wfm_save_status_presenca(user, {"operacao": "OPA", "rotulo": "Licença", "sigla": "LC", "categoria": "FALTA"})
    assert _status(e) == 403
    with pytest.raises(HTTPException) as e:
        repo.wfm_excluir_status_presenca(user, 1, "OPA")
    assert _status(e) == 403
    assert repo.conn.c.executados == []  # barrado antes de tocar no banco


def test_operacao_fora_do_escopo_e_barrada():
    repo = _Repo(_Cursor([]))
    user = _usuario(operacoes=("OPA",))
    with pytest.raises(HTTPException) as e:
        repo.wfm_save_status_presenca(user, {"operacao": "OPB", "rotulo": "Licença", "sigla": "LC", "categoria": "FALTA"})
    assert _status(e) == 403
    with pytest.raises(HTTPException) as e:
        repo.wfm_excluir_status_presenca(user, 1, "OPB")
    assert _status(e) == 403
    with pytest.raises(HTTPException) as e:
        repo.wfm_list_status_presenca(user, "OPB")
    assert _status(e) == 403


def test_status_de_outra_operacao_nao_e_encontrado():
    cur = _Cursor([("FROM dbo.wfm_presenca_status WHERE id_status", None)])
    repo = _repo_com_operacao(cur)
    with pytest.raises(HTTPException) as e:
        repo.wfm_excluir_status_presenca(_usuario(), 99, "OPA")
    assert _status(e) == 404
    sql, params = next(x for x in cur.executados if "WHERE id_status" in x[0])
    assert "AND operacao = ?" in sql and params == (99, "OPA")


def test_status_de_sistema_nao_se_edita_nem_exclui():
    repo = _repo_com_operacao(_Cursor([]))
    with pytest.raises(HTTPException) as e:  # criar com código de sistema
        repo.wfm_save_status_presenca(_usuario(), {"operacao": "OPA", "codigo": "TURNOVER", "rotulo": "Desligado", "sigla": "DS", "categoria": "FORA_CALCULO"})
    assert _status(e) == 400
    # linha com código de sistema (só se alguém inseriu à mão): bloqueia editar e excluir
    linha = ("TURNOVER", "TO", "Turnover", "FORA_CALCULO", 1)
    cur = _Cursor([("WHERE operacao = ? AND sigla = ?", None), ("FROM dbo.wfm_presenca_status WHERE id_status", linha)])
    repo = _repo_com_operacao(cur)
    with pytest.raises(HTTPException) as e:
        repo.wfm_save_status_presenca(_usuario(), {"operacao": "OPA", "rotulo": "X", "sigla": "XY", "categoria": "FALTA"}, 5)
    assert _status(e) == 403
    with pytest.raises(HTTPException) as e:
        repo.wfm_excluir_status_presenca(_usuario(), 5, "OPA")
    assert _status(e) == 403


def test_usado_em_lancamento_so_desativa():
    linha = ("LIC", "LC", "Licença", "AUSENCIA_PLANEJADA", 1)
    respostas = [("WHERE operacao = ? AND sigla = ?", None), ("FROM dbo.wfm_presenca_status WHERE id_status", linha),
                 ("FROM dbo.wfm_presencas WHERE status = ?", (1,))]
    # excluir: recusado, nada apagado
    cur = _Cursor(respostas)
    with pytest.raises(HTTPException) as e:
        _repo_com_operacao(cur).wfm_excluir_status_presenca(_usuario(), 5, "OPA")
    assert _status(e) == 409 and not any(s.startswith("DELETE") for s, _ in cur.executados)
    # mudar a categoria (mudaria as contas do histórico): recusado
    cur = _Cursor(respostas)
    with pytest.raises(HTTPException) as e:
        _repo_com_operacao(cur).wfm_save_status_presenca(_usuario(), {"operacao": "OPA", "rotulo": "Licença", "sigla": "LC", "categoria": "FALTA"}, 5)
    assert _status(e) == 409 and not any(s.startswith("UPDATE") for s, _ in cur.executados)
    # só desativar: aceito
    cur = _Cursor(respostas)
    r = _repo_com_operacao(cur).wfm_save_status_presenca(_usuario(), {"operacao": "OPA", "rotulo": "Licença", "sigla": "LC", "categoria": "AUSENCIA_PLANEJADA", "ativo": False}, 5)
    assert r["success"] and r["codigo"] == "LIC"
    upd = next(p for s, p in cur.executados if s.startswith("UPDATE dbo.wfm_presenca_status"))
    assert upd[3] == 0 and upd[-1] == "OPA"
    assert not any("UPDATE dbo.wfm_presencas" in s or "DELETE FROM dbo.wfm_presencas" in s for s, _ in cur.executados)  # histórico intocado


def test_nao_usado_pode_ser_excluido():
    linha = ("LIC", "LC", "Licença", "AUSENCIA_PLANEJADA")
    cur = _Cursor([("FROM dbo.wfm_presenca_status WHERE id_status", linha), ("FROM dbo.wfm_presencas WHERE status = ?", None)])
    assert _repo_com_operacao(cur).wfm_excluir_status_presenca(_usuario(), 5, "OPA") == {"success": True}
    assert any(s.startswith("DELETE FROM dbo.wfm_presenca_status") and p == (5, "OPA") for s, p in cur.executados)


def test_lancamento_aceita_personalizado_ativo_so_da_propria_operacao():
    catalogo = [("LIC", "LC", "Licença", "AUSENCIA_PLANEJADA", 1), ("VELHO", "VE", "Antigo", "FALTA", 0)]
    repo = _Repo(_Cursor([("FROM dbo.wfm_presenca_status WHERE operacao", catalogo)]))
    cur = repo.conn.c
    repo._wfm_exigir_status_presenca(cur, "OPA", "TURNOVER")  # sistema: sempre
    repo._wfm_exigir_status_presenca(cur, "OPA::ESCALA-1", "LIC")  # escala herda os da operação-base
    assert cur.executados[-1][1] == ("OPA",)
    with pytest.raises(HTTPException) as e:
        repo._wfm_exigir_status_presenca(cur, "OPA", "VELHO")  # desativado não se lança mais
    assert _status(e) == 400
    with pytest.raises(HTTPException) as e:
        _Repo(_Cursor([("FROM dbo.wfm_presenca_status WHERE operacao", [])]))._wfm_exigir_status_presenca(_Cursor([]), "OPB", "LIC")
    assert _status(e) == 400


def _linha_diario(id_operador, dia, status_dia, autor="Sup", operacao="OPA"):
    return (id_operador, dia, status_dia, None, autor, operacao, None)


def test_diario_abs_do_dia_tira_to_e_usa_categoria_do_personalizado():
    presencas = [_linha_diario(i, date(2026, 11, 30), s) for i, s in
                 ((1, "PRESENTE"), (2, "TURNOVER"), (3, "DESLIG"), (4, "FALTA"), (5, "LIC"), (6, "AFASTAMENTO_INSS"))]
    catalogo = [("DESLIG", "DS", "Desligado", "FORA_CALCULO", 1), ("LIC", "LC", "Licença", "AUSENCIA_PLANEJADA", 0)]
    cur = _Cursor([("FROM dbo.wfm_presencas WHERE data", presencas), ("FROM dbo.wfm_presenca_status WHERE operacao", catalogo)])
    r = _Repo(cur)._db_presenca_do_dia(cur, "OPA", date(2026, 11, 30))
    assert r["lancamentos"] == 4  # TO e o "fora do cálculo" personalizado não contam nem como lançamento
    assert (r["presentes"], r["faltas"], r["folgas"], r["ferias"], r["escalados"]) == (1, 1, 1, 1, 2)
    assert r["abs"] == 50.0


def test_relatorio_mostra_o_nome_do_personalizado_mas_conta_pela_categoria():
    from rh_api.repositories.wfm_relatorios import WfmRelatoriosRepositoryMixin as Rel

    d = date(2026, 11, 30)
    dado = {"presencas": {(1, d): {"status": "FOLGA", "status_original": "LIC", "rotulo": "Licença"},
                          (2, d): {"status": "FALTA", "status_original": "FALTA", "rotulo": None}}}
    assert Rel._wfm_rel_status(dado, 1, d) == "FOLGA"  # conta pela categoria
    assert Rel._wfm_rel_rotulo(dado, 1, d, "FOLGA") == "Licença"  # mostra o nome cadastrado
    assert Rel._wfm_rel_rotulo(dado, 2, d, "FALTA") == "Falta"
    assert Rel._wfm_rel_rotulo(dado, 3, d, "SEM_LANCAMENTO") == "Sem lançamento"


# ------------------------------------------------------------------ TO vale daquele dia em diante (derivado na leitura)
def _d(dia: int) -> date:
    return date(2026, 12, dia)


def test_to_herda_para_os_dias_seguintes_e_nao_antes():
    herdado = ps.dias_turnover_herdado([(1, _d(10), "TURNOVER", True)], _d(1), _d(15))
    assert herdado == {(1, _d(n)) for n in range(11, 16)}  # o dia 10 já é TO lançado; antes do dia 10, nada
    assert ps.dias_turnover_herdado([(1, _d(10), "TURNOVER", True)], _d(1), _d(9)) == set()


def test_lancamento_manual_posterior_readmite_e_automatico_nao():
    manual = ps.dias_turnover_herdado([(1, _d(10), "TURNOVER", True), (1, _d(13), "PRESENTE", True)], _d(1), _d(15))
    assert manual == {(1, _d(11)), (1, _d(12))}
    auto = ps.dias_turnover_herdado([(1, _d(10), "TURNOVER", True), (1, _d(12), "PRESENTE", False)], _d(1), _d(15))
    assert auto == {(1, _d(n)) for n in range(11, 16)}  # o automático do dia 12 é substituído pelo TO
    # novo TO depois da readmissão volta a valer; período que começa depois do TO também herda
    de_novo = ps.dias_turnover_herdado([(1, _d(2), "TURNOVER", True), (1, _d(5), "FALTA", True), (1, _d(8), "TURNOVER", True)], _d(6), _d(10))
    assert de_novo == {(1, _d(9)), (1, _d(10))}
    assert ps.dias_turnover_herdado([(1, _d(2), "TURNOVER", True)], _d(20), _d(21)) == {(1, _d(20)), (1, _d(21))}


def test_so_o_turnover_propaga():
    # personalizado "fora do cálculo" vale só no dia (aqui ele é um lançamento manual comum e até readmite)
    assert ps.dias_turnover_herdado([(1, _d(10), "DESLIG", True)], _d(1), _d(15)) == set()
    assert ps.dias_turnover_herdado([(1, _d(10), "TURNOVER", True), (2, _d(12), "FALTA", True)], _d(11), _d(11)) == {(1, _d(11))}


def _regras_to(com_to, linhas):
    """Respostas do cursor falso para as 2 consultas da herança: quem tem TO (passo 1) e os lançamentos deles (passo 2)."""
    return [("GROUP BY id_operador", com_to), ("AND id_operador IN", linhas)]


def test_heranca_em_dois_passos_sem_correlacao_e_isola_a_operacao_base():
    cur = _Cursor(_regras_to([(1, None)], [(1, _d(10), "TURNOVER", "Sup"), (1, _d(12), "PRESENTE", ps.PRESENCA_AUTOMATICA)]))
    herdado = _Repo(cur)._wfm_turnover_herdado(cur, "OP_A::ESCALA-1", _d(1), _d(14), [1, 2])
    assert herdado == {(1, _d(11)), (1, _d(12)), (1, _d(13)), (1, _d(14))}
    assert len(cur.executados) == 3 and "usuarios_desligamento" in cur.executados[1][0]  # V081: 1 consulta a mais (desligamento irreversível)
    (sql1, p1), _deslig, (sql2, p2) = cur.executados
    for sql in (sql1, sql2):
        assert "INSERT" not in sql.upper() and "UPDATE" not in sql.upper()  # derivado: nada é gravado
        assert sql.upper().count("SELECT") == 1  # sem subconsulta correlacionada
    assert p1 == (_d(1), "OP_A", "OP[_]A::%", _d(14), 1, 2)  # só a operação-base e as escalas dela, só os ids pedidos
    assert p2 == ("OP_A", "OP[_]A::%", _d(1), _d(14), 1)  # passo 2 só para quem tem TO, desde o início do período


def test_heranca_le_desde_o_ultimo_to_anterior_ao_periodo():
    cur = _Cursor(_regras_to([(1, _d(2)), (3, None)], [(1, _d(2), "TURNOVER", "Sup"), (3, _d(21), "TURNOVER", "Sup")]))
    assert _Repo(cur)._wfm_turnover_herdado(cur, "OPA", _d(20), _d(22)) == {(1, _d(20)), (1, _d(21)), (1, _d(22)), (3, _d(22))}
    assert cur.executados[2][1] == ("OPA", "OPA::%", _d(2), _d(22), 1, 3)  # [1] é a consulta de desligamentos (V081)


def test_heranca_sem_to_para_na_primeira_consulta():
    cur = _Cursor(_regras_to([], [(1, _d(10), "TURNOVER", "Sup")]))
    assert _Repo(cur)._wfm_turnover_herdado(cur, "OPA", _d(1), _d(14)) == set()
    assert len(cur.executados) == 2  # caso comum: ninguém em TO: a consulta de TO + a de desligamentos (V081), nenhuma segunda de lançamentos
    assert "usuarios_desligamento" in cur.executados[1][0]


def test_diario_tira_o_to_herdado_mesmo_com_presenca_automatica():
    hoje = _d(15)
    cur = _Cursor([("FROM dbo.wfm_presencas WHERE data", [_linha_diario(1, hoje, "PRESENTE"), _linha_diario(2, hoje, "PRESENTE"), _linha_diario(3, hoje, "FALTA")]),
                   *_regras_to([(2, _d(10))], [(2, _d(10), "TURNOVER", "Sup"), (2, hoje, "PRESENTE", ps.PRESENCA_AUTOMATICA)])])
    r = _Repo(cur)._db_presenca_do_dia(cur, "OPA", hoje)
    assert (r["lancamentos"], r["presentes"], r["faltas"], r["escalados"]) == (2, 1, 1, 2)


def test_presenca_automatica_nao_grava_para_quem_esta_em_to_herdado():
    from rh_api.repositories import wfm_escala
    from rh_api.repositories.wfm_escala import WfmEscalaRepositoryMixin

    wfm_escala._PRESENCA_AUTOMATICA_FEITA.clear()
    ontem = date.today() - timedelta(days=1)
    cur = _Cursor([("FROM dbo.wfm_escala_itens", [("OPA",)]), *_regras_to([(7, ontem)], [(7, ontem, "TURNOVER", "Sup")])])

    class Repo(WfmPresencaStatusRepositoryMixin, WfmEscalaRepositoryMixin):
        def __init__(self):
            self.conn = _Conn(cur)

        def _connect(self):
            return self.conn

        def wfm_audit(self, *a, **k):
            pass

    gravadas = Repo().wfm_presenca_automatica_login(SimpleNamespace(id_usuario=7))
    assert gravadas == 0  # TO de ontem vale hoje: nenhuma presença automática
    assert not any("INSERT INTO dbo.wfm_presencas" in s for s, _ in cur.executados)

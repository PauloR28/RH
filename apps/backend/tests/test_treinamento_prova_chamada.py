"""Treinamentos (V092): prova por módulo, gabarito restrito e chamada por módulo. Sem banco: repositório e cursor
falsos, dados sintéticos."""

from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

API_DIR = Path(__file__).resolve().parents[1]
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

from rh_api.auth import AuthenticatedUser
from rh_api.dependencies import get_current_user, get_repository
from rh_api.rbac import ROLE_OPERATOR, ROLE_SUPERVISOR, get_role_permissions
from rh_api.repositories import treinamentos_prova_schema, wfm_escala
from rh_api.repositories.treinamento_chamada import TreinamentoChamadaMixin
from rh_api.repositories.wfm_escala import WfmEscalaRepositoryMixin
from rh_api.routers.onboarding import router
from rh_api.schemas.onboarding import OnboardingTrilhaItemInput, ProvaModuloInput

MIGRATIONS = API_DIR.parents[1] / "infra" / "sql" / "migrations"
QUESTAO = {"enunciado": "Pergunta?", "pontos": 2, "alternativas": ["A", "B"], "correta": 1}
PROVA = {"tem": True, "nota_minima": 7, "tempo_minutos": 30, "questoes": [QUESTAO]}


def test_prova_valida_e_sem_prova_ignora_o_resto():
    assert ProvaModuloInput(**PROVA).questoes[0].correta == 1
    assert ProvaModuloInput(tem=False, nota_minima="", questoes=[{}]).model_dump()["questoes"] == []
    assert OnboardingTrilhaItemInput(titulo="M").prova is None


@pytest.mark.parametrize(
    "mudanca",
    [
        {"nota_minima": 11},
        {"nota_minima": None},
        {"tempo_minutos": 0},
        {"questoes": []},
        {"questoes": [{**QUESTAO, "pontos": 11}]},
        {"questoes": [{**QUESTAO, "pontos": 0}]},
        {"questoes": [{**QUESTAO, "alternativas": ["A"]}]},
        {"questoes": [{**QUESTAO, "alternativas": ["A", " "]}]},
        {"questoes": [{**QUESTAO, "correta": 2}]},
        {"questoes": [{**QUESTAO, "enunciado": " "}]},
    ],
)
def test_prova_invalida_e_recusada(mudanca):
    with pytest.raises(ValidationError):
        ProvaModuloInput(**{**PROVA, **mudanca})


class _CursorProva:
    def __init__(self):
        self.versoes: list[dict] = []
        self._linha = None

    def execute(self, sql, params):
        ativa = next((v for v in self.versoes if v["ativa"]), None)
        if sql.startswith("SELECT id_prova"):
            self._linha = (ativa["id"], ativa["nota"], ativa["tempo"], ativa["q"]) if ativa else None
        elif sql.startswith("SELECT COALESCE"):
            self._linha = (len(self.versoes),)
        elif sql.startswith("UPDATE"):
            for versao in self.versoes:
                versao["ativa"] = False
        else:
            assert "INSERT INTO treinamentos_provas" in sql
            self.versoes.append({"id": params[2], "nota": params[4], "tempo": params[5], "q": params[6], "ativa": True})

    def fetchone(self):
        return self._linha


def test_editar_cria_versao_nova_e_nunca_apaga():
    repo, cursor = TreinamentoChamadaMixin(), _CursorProva()

    def gravar(prova):
        repo._gravar_prova(cursor, 1, 2, "M", prova)

    gravar(PROVA)
    gravar(PROVA)  # igual: mesma versão
    gravar(None)  # editor que não conhece a prova: mantém
    assert [v["ativa"] for v in cursor.versoes] == [True]
    gravar({**PROVA, "nota_minima": 8})
    gravar({"tem": False})
    assert [(v["nota"], v["ativa"]) for v in cursor.versoes] == [(7.0, False), (8.0, False)]


def test_migration_confere_e_rollback_cobre_as_tabelas():
    sql = (MIGRATIONS / "V092__treinamentos_prova_chamada.sql").read_text(encoding="utf-8")
    assert sql == treinamentos_prova_schema.render_migration_sql()
    rollback = (MIGRATIONS / "V092__treinamentos_prova_chamada.rollback.sql").read_text(encoding="utf-8")
    assert "treinamentos_provas" in rollback and "treinamentos_chamadas" in rollback


class _Cursor:
    def execute(self, *_):
        return None

    def fetchall(self):
        return [(1, "op-a", "Operação A"), (2, "op-b", "Operação B")]


class _Conn:
    def cursor(self):
        return _Cursor()

    def close(self):
        pass


def _atribuicao(ident, usuario, *, registro=None, status="em_andamento", local="Sala"):
    return {
        "id_onboarding": ident, "trilha_id": 10, "id_usuario": usuario, "id_registro": registro, "status": status,
        "data_prevista": None, "local": local, "ministrante": "pessoa.teste", "iniciado_por": "rh",
        "nome": f"Pessoa {ident}", "tem_chamada": 0,
    }


class _Repo:
    def __init__(self, *, operacao=1, com_prova=True):
        self.operacao, self.com_prova = operacao, com_prova
        self.atribuicoes = [_atribuicao(100, 5), _atribuicao(101, 6), _atribuicao(103, None, registro=900), _atribuicao(104, 8, local="Outra")]
        self.gravadas: dict[int, dict] = {}
        self.salvas: list = []
        self.dias: dict = {}
        self.lancadas: list = []

    def wfm_dia_para_treinamento(self, id_usuario, _data, _operacao):
        return self.dias.get(id_usuario, {"operacoes": ["op-a::NOITE"], "lancamentos": []})

    def wfm_lancar_presenca(self, user, operacao, id_operador, data, status, observacao, *, por_treinamento):
        self.lancadas.append((user.username, operacao, id_operador, status, observacao, por_treinamento))
        return {"success": True}

    def _connect(self):
        return _Conn()

    def record_audit_log(self, **_):
        pass

    def get_onboarding_trilha(self, id_trilha):
        return {"id_trilha": id_trilha, "id_operacao": self.operacao, "itens": [{"id_item": 1, "titulo": "M1"}], "anexos": []}

    def provas_ativas(self, _id):
        return {1: PROVA} if self.com_prova else {}

    def id_prova_ativa(self, _id):
        return 77 if self.com_prova else None

    def alvos_das_atribuicoes(self, ids):
        return [a for a in self.atribuicoes if a["id_onboarding"] in ids]

    def atribuicoes_para_chamada(self, _id):
        return list(self.atribuicoes)

    def chamada_do_modulo(self, _id):
        return self.gravadas

    def operacoes_dos_usuarios(self, ids):
        return {i: {"op-a"} for i in ids}

    def ids_registro_do_email(self, _):
        return []

    def salvar_chamada_modulo(self, *args, **_):
        self.salvas.append(args)
        return []


def _cliente(perfil=ROLE_SUPERVISOR, *, repo=None, permissoes=None, operacoes=("op-a",)):
    repo = repo or _Repo()
    usuario = AuthenticatedUser(
        id_usuario=50, username="pessoa.teste", email="pessoa@teste.local", perfil=perfil,
        permissions=frozenset(get_role_permissions(perfil) if permissoes is None else permissoes),
        operacoes=frozenset(operacoes),
    )
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: usuario
    app.dependency_overrides[get_repository] = lambda: repo
    return TestClient(app), repo


def test_gabarito_para_quem_edita_no_escopo():
    cliente, _ = _cliente()
    assert cliente.get("/onboarding/trilhas/10").json()["itens"][0]["prova"]["questoes"][0]["correta"] == 1


@pytest.mark.parametrize(
    "perfil,permissoes",
    [
        (ROLE_OPERATOR, None),
        (ROLE_OPERATOR, ("onboarding.visualizar", "treinamentos.editar", "treinamentos.criar")),
        (ROLE_SUPERVISOR, ("treinamentos.visualizar", "treinamentos.presenca")),
    ],
)
def test_gabarito_nunca_sai_para_operador_nem_para_quem_nao_edita(perfil, permissoes):
    cliente, _ = _cliente(perfil, permissoes=permissoes)
    resposta = cliente.get("/onboarding/trilhas/10")
    assert resposta.status_code == 200
    assert "prova" not in resposta.json()["itens"][0] and "correta" not in resposta.text


def test_ninguem_marca_a_propria_presenca_nem_libera_a_propria_prova():
    cliente, repo = _cliente()
    repo.atribuicoes[0]["id_usuario"] = 50
    assert cliente.post("/onboarding/chamada/1", json=_corpo((100, True, False), ref=101)).status_code == 403
    assert cliente.post("/onboarding/chamada/1", json=_corpo((100, True, True), ref=101)).status_code == 403
    assert not repo.salvas
    assert cliente.post("/onboarding/chamada/1", json=_corpo((100, False, False), (101, True, False))).status_code == 200
    assert [x["id_onboarding"] for x in repo.salvas[0][4]] == [101]


def test_gabarito_so_para_autor_ou_editor_que_nao_participa():
    cliente, repo = _cliente(permissoes=("treinamentos.visualizar", "treinamentos.criar"))
    assert "correta" not in cliente.get("/onboarding/trilhas/10").text
    cliente, repo = _cliente()
    repo.atribuicoes[0]["id_usuario"] = 50
    assert "correta" not in cliente.get("/onboarding/trilhas/10").text


def _corpo(*linhas, data=None, ref=100):
    return {
        "id_onboarding_ref": ref,
        "data_modulo": (data or date.today()).isoformat(),
        "participantes": [{"id_onboarding": i, "presente": p, "liberar_prova": lib} for i, p, lib in linhas],
    }


def test_chamada_lista_a_turma_inclusive_quem_entrou_depois():
    cliente, repo = _cliente()
    def nomes():
        return [p["id_onboarding"] for p in cliente.get("/onboarding/chamada/1?id_onboarding=100").json()["participantes"]]

    assert nomes() == [100, 101, 103]
    repo.atribuicoes.append(_atribuicao(105, 9))
    assert nomes() == [100, 101, 103, 105]


def test_chamada_grava_presenca_e_libera_a_versao_ativa():
    cliente, repo = _cliente()
    assert cliente.post("/onboarding/chamada/1", json=_corpo((100, True, True), (101, False, False))).status_code == 200
    linhas = repo.salvas[0][4]
    assert [(x["presente"], x["prova_id"]) for x in linhas] == [(True, 77), (False, None)]


def test_prova_liberada_mantem_a_versao_e_trava_a_presenca():
    cliente, repo = _cliente()
    repo.gravadas = {100: {"data_modulo": date.today(), "presente": True, "prova_id": 70}}
    assert cliente.post("/onboarding/chamada/1", json=_corpo((100, False, False))).status_code == 409
    assert not repo.salvas
    assert cliente.post("/onboarding/chamada/1", json=_corpo((100, True, True))).status_code == 200
    assert repo.salvas[0][4][0]["prova_id"] == 70


@pytest.mark.parametrize(
    "linha,com_prova",
    [((100, False, True), True), ((100, True, True), False), ((103, True, True), True), ((104, True, False), True)],
)
def test_liberacao_ou_participante_invalido_nao_grava_nada(linha, com_prova):
    cliente, repo = _cliente(repo=_Repo(com_prova=com_prova))
    assert cliente.post("/onboarding/chamada/1", json=_corpo((101, True, False), linha)).status_code == 400
    assert not repo.salvas


def test_data_futura_e_modulo_de_outro_treinamento():
    cliente, repo = _cliente()
    assert cliente.post("/onboarding/chamada/1", json=_corpo((100, True, False), data=date.today() + timedelta(days=1))).status_code == 400
    assert cliente.post("/onboarding/chamada/2", json=_corpo((100, True, False))).status_code == 404
    assert not repo.salvas


def test_sem_recrutamento_a_linha_de_candidato_fica_fora():
    cliente, _ = _cliente(permissoes=("treinamentos.presenca",))
    ids = [p["id_onboarding"] for p in cliente.get("/onboarding/chamada/1?id_onboarding=100").json()["participantes"]]
    assert ids == [100, 101]


@pytest.mark.parametrize(
    "argumentos",
    [
        {"perfil": ROLE_OPERATOR},
        {"perfil": ROLE_OPERATOR, "permissoes": ("treinamentos.presenca",)},
        {"permissoes": ("treinamentos.editar",)},
        {"repo": _Repo(operacao=2)},
        {"operacoes": ("op-b",)},
    ],
)
def test_chamada_negada_por_permissao_ou_escopo(argumentos):
    cliente, repo = _cliente(**argumentos)
    repo.atribuicoes[0]["ministrante"] = "outra.pessoa"
    assert cliente.get("/onboarding/chamada/1?id_onboarding=100").status_code == 403
    assert cliente.post("/onboarding/chamada/1", json=_corpo((100, True, False))).status_code == 403
    assert not repo.salvas


def _salvar_um(repo, presente=True):
    cliente, _ = _cliente(permissoes=("treinamentos.presenca",), repo=repo)
    resposta = cliente.post("/onboarding/chamada/1", json=_corpo((101, presente, False)))
    assert resposta.status_code == 200 and repo.salvas
    return [a["motivo"] for a in resposta.json()["avisos"]]


def test_presente_com_turno_e_sem_lancamento_vai_para_a_escala_propria():
    repo = _Repo()
    assert _salvar_um(repo) == []
    assert repo.lancadas == [("pessoa.teste", "op-a::NOITE", 6, "PRESENTE", "Treinamento", True)]


@pytest.mark.parametrize(
    "dia,motivo",
    [
        ({"operacoes": ["op-a"], "lancamentos": [("FALTA", "")]}, "já lançado: Falta"),
        ({"operacoes": ["op-a"], "lancamentos": [("ATESTADO", "")]}, "já lançado: Atestado"),
        ({"operacoes": ["op-a"], "lancamentos": [("TURNOVER", "")]}, "já lançado: Turnover"),
        ({"operacoes": [], "lancamentos": []}, "sem turno de trabalho no dia"),
    ],
)
def test_com_status_ou_sem_turno_so_avisa(dia, motivo):
    repo = _Repo()
    repo.dias = {6: dia}
    assert _salvar_um(repo) == [motivo] and not repo.lancadas


def test_correcao_nao_remove_e_falha_nao_perde_a_chamada():
    repo = _Repo()
    repo.gravadas = {101: {"data_modulo": date.today(), "presente": True, "prova_id": None}}
    repo.dias = {6: {"operacoes": ["op-a"], "lancamentos": [("PRESENTE", "Treinamento")]}}
    assert "mantida na escala" in _salvar_um(repo, presente=False)[0] and not repo.lancadas

    repo = _Repo()
    repo.wfm_dia_para_treinamento = lambda *_: 1 / 0
    assert _salvar_um(repo) == ["não foi possível lançar na escala"]


@pytest.mark.parametrize("existe", [True, False])
def test_lancamento_por_treinamento_audita_sem_exigir_a_chave_e_nunca_sobrescreve(existe):
    sqls, auditoria = [], []

    class Cursor:
        def execute(self, sql, _params):
            sqls.append(sql)

        def fetchone(self):
            return (1, "FALTA", "") if existe else None

    class Repo(WfmEscalaRepositoryMixin):
        def _connect(self):
            return type("C", (), {"cursor": lambda _s: Cursor(), "commit": lambda _s: None, "close": lambda _s: None})()

        def _wfm_exigir_chave(self, *_):
            raise AssertionError("não exige a chave de lançamento")

        def _wfm_exigir_operacao(self, _c, _u, operacao, **_):
            return operacao

        def _wfm_exigir_status_presenca(self, *_):
            pass

        def _wfm_operador_da_operacao(self, *_):
            pass

        def wfm_audit(self, _cursor, user, **dados):
            auditoria.append((user.username, dados["acao"]))

    usuario = AuthenticatedUser(id_usuario=50, username="pessoa.teste", perfil=ROLE_SUPERVISOR)
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(wfm_escala, "desligamentos_da_operacao", lambda *_: {})
        feito = Repo().wfm_lancar_presenca(usuario, "op-a", 6, date.today(), "PRESENTE", "Treinamento", por_treinamento=True)
    assert feito["success"] is not existe
    assert any(s.startswith(("INSERT", "UPDATE")) for s in sqls) is not existe
    assert auditoria == ([] if existe else [("pessoa.teste", "lancar_presenca")])


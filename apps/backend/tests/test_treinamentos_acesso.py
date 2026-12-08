"""Acesso aos Treinamentos (07/dez/2026): Operador só vê o próprio; Supervisor e Qualidade criam/editam/lançam presença;
gravações respeitam o escopo de operação. Sem banco: repositório falso e dados sintéticos."""

from __future__ import annotations

import inspect
import sys
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

API_DIR = Path(__file__).resolve().parents[1]
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

from rh_api.acesso_catalogo import funcao_de
from rh_api.auth import AuthenticatedUser
from rh_api.dependencies import get_current_user, get_repository
from rh_api.rbac import ROLE_OPERATOR, ROLE_QUALIDADE, ROLE_SUPERVISOR, get_role_permissions
from rh_api.repositories import treinamentos_permissoes_schema as esquema
from rh_api.repositories.onboarding import OnboardingRepositoryMixin
from rh_api.routers.onboarding import router
from rh_api.services import acesso

MIGRATIONS = API_DIR.parents[1] / "infra" / "sql" / "migrations"
NOVAS = {"treinamentos.visualizar", "treinamentos.criar", "treinamentos.editar", "treinamentos.presenca"}


class _Cursor:
    def execute(self, sql, *args):
        self.sql = sql

    def fetchall(self):
        if "dbo.operacoes" in self.sql:
            return [(1, "op-a", "Operação A"), (2, "op-b", "Operação B")]
        return []


class _Conn:
    def cursor(self):
        return _Cursor()

    def close(self):
        pass


class _Repo:
    trilhas = {10: 1, 20: 2, 30: None}  # id_trilha -> id_operacao
    atribuicoes = [
        {"id_onboarding": 100, "trilha_id": 10, "id_usuario": 5, "id_registro": None},
        {"id_onboarding": 101, "trilha_id": 10, "id_usuario": 6, "id_registro": None},
        {"id_onboarding": 102, "trilha_id": 20, "id_usuario": 7, "id_registro": None},
        {"id_onboarding": 103, "trilha_id": 30, "id_usuario": None, "id_registro": 900},
        {"id_onboarding": 104, "trilha_id": 30, "id_usuario": 7, "id_registro": None, "ministrante": "pessoa.teste", "iniciado_por": "rh"},
        {"id_onboarding": 105, "trilha_id": 30, "id_usuario": 7, "id_registro": None, "ministrante": "pessoa.teste", "iniciado_por": "pessoa.teste"},
    ]

    def __init__(self):
        self.gravacoes: list[str] = []

    def _connect(self):
        return _Conn()

    def record_audit_log(self, **_kwargs):
        pass

    def __getattr__(self, nome):
        if nome.startswith(("create_", "save_", "update_", "delete_", "atribuir_", "start_", "set_")):
            def gravar(*_args, **_kwargs):
                self.gravacoes.append(nome)
                return {"trilha": {"id_trilha": 1}, "id_trilha": 1}

            return gravar
        raise AttributeError(nome)

    def get_onboarding_trilha(self, id_trilha):
        return {"id_trilha": id_trilha, "id_operacao": self.trilhas[id_trilha], "criado_por": "outra.pessoa", "anexos": []}

    def list_onboarding_assignments(self, **_kwargs):
        return [dict(item) for item in self.atribuicoes]

    def list_onboarding_trilhas(self, **_kwargs):
        return [self.get_onboarding_trilha(i) for i in self.trilhas]

    def alvos_das_atribuicoes(self, ids):
        return [item for item in self.atribuicoes if item["id_onboarding"] in ids]

    def operacoes_dos_usuarios(self, ids):
        todos = {5: {"op-a"}, 6: {"op-a"}, 7: {"op-b"}}
        return {i: todos[i] for i in ids if i in todos}

    def ids_registro_do_email(self, _email):
        return []

    def atribuicao_do_item(self, id_item):
        return id_item

    def search_usuarios_ministrante(self, _busca):
        return [{"id_usuario": 6}, {"id_usuario": 7}]

    def list_process_trainings(self, **_kwargs):
        return [{"vaga": "x"}]

    def search_participantes_treinamento(self, _busca):
        return {"candidatos": [{"id_registro": 900}], "usuarios": [{"id_usuario": 5}, {"id_usuario": 7}]}


def _cliente(perfil, *, operacoes=("op-a",), permissoes=None):
    repo = _Repo()
    usuario = AuthenticatedUser(
        id_usuario=5,
        username="pessoa.teste",
        email="pessoa@teste.local",
        perfil=perfil,
        permissions=frozenset(get_role_permissions(perfil) if permissoes is None else permissoes),
        operacoes=frozenset(operacoes),
    )
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: usuario
    app.dependency_overrides[get_repository] = lambda: repo
    return TestClient(app), repo


def test_operador_so_ve_o_proprio():
    cliente, _repo = _cliente(ROLE_OPERATOR)
    resposta = cliente.get("/onboarding/assignments")
    assert resposta.status_code == 200
    assert [item["id_onboarding"] for item in resposta.json()] == [100]  # colega da mesma operação (101) fica de fora
    assert cliente.get("/onboarding/candidatos/900").status_code == 403
    assert cliente.get("/onboarding/processos-treinamentos").json() == []
    assert cliente.get("/onboarding/processos-treinamentos/1/candidatos").status_code == 403
    assert all("criado_por" not in item for item in cliente.get("/onboarding/trilhas").json())
    for rota in ("/onboarding/participantes/busca?busca=a", "/onboarding/relatorios/presenca", "/onboarding/usuarios/busca"):
        assert cliente.get(rota).status_code == 403, rota
    assert cliente.post("/onboarding/assignments/presenca", json={"presencas": [{"id_onboarding": 101}]}).status_code == 403


@pytest.mark.parametrize("perfil", [ROLE_SUPERVISOR, ROLE_QUALIDADE])
def test_supervisor_e_qualidade_criam_editam_e_lancam_presenca(perfil):
    assert NOVAS <= set(get_role_permissions(perfil))
    cliente, repo = _cliente(perfil)
    assert cliente.post("/onboarding/treinamentos", json={"nome": "Treino", "id_operacao": 1, "modalidade": "presencial",
                                                          "participantes_usuarios": [6]}).status_code == 200
    assert cliente.post("/onboarding/assignments/presenca", json={"presencas": [{"id_onboarding": 101, "presente": True}]}).status_code == 200
    assert cliente.post("/onboarding/usuarios/iniciar", json={"trilha_id": 10, "ids_usuarios": [6]}).status_code == 200
    assert "save_onboarding_attendance" in repo.gravacoes


def test_qualidade_nao_abre_processo_seletivo():
    assert {"onboarding.criar", "onboarding.editar", "onboarding.gerenciar"}.isdisjoint(get_role_permissions(ROLE_QUALIDADE))
    cliente, repo = _cliente(ROLE_QUALIDADE)
    assert cliente.get("/onboarding/candidatos/900").status_code == 403
    assert cliente.get("/onboarding/candidatos-elegiveis").status_code == 403
    assert cliente.get("/onboarding/processos-treinamentos").json() == []
    assert cliente.get("/onboarding/participantes/busca?busca=a").json() == {"candidatos": [], "usuarios": [{"id_usuario": 5}]}
    assert cliente.post("/onboarding/candidatos/iniciar", json={"id_registro": 900, "trilha_id": 10}).status_code == 403
    assert repo.gravacoes == []


@pytest.mark.parametrize(
    "metodo, rota, corpo",
    [
        ("post", "/onboarding/assignments/presenca", {"presencas": [{"id_onboarding": 101}, {"id_onboarding": 102}]}),
        ("delete", "/onboarding/assignments/102", None),
        ("post", "/onboarding/usuarios/iniciar", {"trilha_id": 20, "ids_usuarios": [6]}),
        ("post", "/onboarding/usuarios/iniciar", {"trilha_id": 10, "ids_usuarios": [7]}),
        ("post", "/onboarding/usuarios/iniciar", {"trilha_id": 10, "operacoes": ["op-b"]}),
        ("post", "/onboarding/trilhas", {"nome": "Treino", "id_operacao": 2}),
        ("post", "/onboarding/treinamentos", {"nome": "Treino", "id_operacao": 1, "modalidade": "presencial", "participantes_usuarios": [7]}),
    ],
)
def test_gravacao_fora_da_operacao_e_negada_sem_gravar_nada(metodo, rota, corpo):
    cliente, repo = _cliente(ROLE_SUPERVISOR)
    resposta = getattr(cliente, metodo)(rota, **({"json": corpo} if corpo is not None else {}))
    assert resposta.status_code == 403, resposta.text
    assert repo.gravacoes == []


def test_sem_operacao_vinculada_segue_sem_restricao():
    cliente, _repo = _cliente(ROLE_SUPERVISOR, operacoes=())
    assert cliente.post("/onboarding/assignments/presenca", json={"presencas": [{"id_onboarding": 102}]}).status_code == 200


def test_permissoes_aparecem_na_funcao_treinamentos_e_migration_confere():
    assert {funcao_de(chave).id for chave in NOVAS} == {"treinamentos"}
    assert not NOVAS & set(get_role_permissions(ROLE_OPERATOR))
    assert (MIGRATIONS / "V090__treinamentos_permissoes.sql").read_text(encoding="utf-8") == esquema.render_migration_sql()
    assert (MIGRATIONS / "V090__treinamentos_permissoes.rollback.sql").read_text(encoding="utf-8") == esquema.render_rollback_sql()


def test_area_ou_funcao_desligada_tira_as_chaves(monkeypatch):
    acesso.definir_carregador(lambda: acesso.EstadoModulos())
    try:
        monkeypatch.setenv("RH_AREAS_INATIVAS", "")
        assert NOVAS <= acesso.filtrar_permissoes(NOVAS)
        monkeypatch.setenv("RH_AREAS_INATIVAS", "treinamentos")
        assert not acesso.filtrar_permissoes(NOVAS)
    finally:
        acesso.definir_carregador(None)


def test_chaves_de_treinamento_mandam_mesmo_com_onboarding_editar():
    cliente, repo = _cliente(ROLE_SUPERVISOR, permissoes={"onboarding.visualizar", "onboarding.editar"})
    assert cliente.post("/onboarding/assignments/presenca", json={"presencas": [{"id_onboarding": 101}]}).status_code == 403
    assert cliente.delete("/onboarding/assignments/101").status_code == 403
    assert cliente.delete("/onboarding/trilhas/10").status_code == 403
    assert cliente.post("/onboarding/trilhas", json={"nome": "Treino"}).status_code == 403
    assert cliente.post("/onboarding/candidatos/iniciar", json={"id_registro": 900, "trilha_id": 10}).status_code in (403, 404)
    assert repo.gravacoes == []


def test_quem_tinha_a_chave_antiga_recebe_a_equivalente():
    for perfil, chaves in (("rh", NOVAS), ("analista_ti", NOVAS), ("gestor", {"treinamentos.visualizar", "treinamentos.criar"})):
        assert chaves <= set(get_role_permissions(perfil)), perfil
    assert "treinamentos.editar" not in get_role_permissions("gestor")
    sql = "\n".join(esquema.equivalencia_statements())
    assert "NOT EXISTS" in sql and "UPDATE" not in sql and f"'{ROLE_OPERATOR}'" in sql


def test_so_treinamentos_nao_ve_nem_altera_linha_de_candidato():
    cliente, repo = _cliente(ROLE_QUALIDADE, operacoes=())
    assert 103 not in [item["id_onboarding"] for item in cliente.get("/onboarding/assignments").json()]
    for resposta in (
        cliente.post("/onboarding/assignments/presenca", json={"presencas": [{"id_onboarding": 103}]}),
        cliente.put("/onboarding/assignments/103", json={"status": "em_andamento"}),
        cliente.delete("/onboarding/assignments/103"),
        cliente.put("/onboarding/itens/103", json={"concluido": True}),
    ):
        assert resposta.status_code == 403, resposta.text
    assert repo.gravacoes == []


def test_ministrante_designado_por_si_mesmo_nao_abre_excecao():
    cliente, repo = _cliente(ROLE_SUPERVISOR)
    assert cliente.post("/onboarding/assignments/presenca", json={"presencas": [{"id_onboarding": 105}]}).status_code == 403
    assert repo.gravacoes == []
    assert cliente.post("/onboarding/assignments/presenca", json={"presencas": [{"id_onboarding": 104}]}).status_code == 200
    assert [item["id_usuario"] for item in cliente.get("/onboarding/usuarios/busca?busca=a").json()] == [6]


def test_ministrante_operador_so_ve_o_proprio_e_outro_perfil_ve_a_turma():
    operador, _ = _cliente(ROLE_OPERATOR, permissoes=get_role_permissions(ROLE_OPERATOR) | NOVAS | {"onboarding.editar"})
    assert [item["id_onboarding"] for item in operador.get("/onboarding/assignments").json()] == [100]
    outro, _ = _cliente("funcionario", operacoes=())
    assert [item["id_onboarding"] for item in outro.get("/onboarding/assignments").json()] == [100, 104, 105]


def test_so_criar_completa_apenas_o_proprio():
    cliente, repo = _cliente(ROLE_SUPERVISOR, permissoes={"treinamentos.criar"})
    assert cliente.put("/onboarding/trilhas/10", json={"nome": "Treino", "id_operacao": 1}).status_code == 403
    repo.get_onboarding_trilha = lambda i: {"id_trilha": i, "id_operacao": 1, "criado_por": "pessoa.teste"}
    assert cliente.put("/onboarding/trilhas/10", json={"nome": "Treino", "id_operacao": 1}).status_code == 200


def test_ministrante_substituido_perde_o_acesso():
    cliente, repo = _cliente("funcionario", operacoes=())
    # Linha reatribuída: o e-mail é de outra pessoa, ainda que o nome coincida (homônimo ou resto antigo).
    repo.atribuicoes = [{"id_onboarding": 200, "trilha_id": 10, "id_usuario": 7, "id_registro": None,
                         "ministrante": "pessoa.teste", "ministrante_email": "novo@teste.local"}]
    assert cliente.get("/onboarding/assignments").json() == []
    repo.atribuicoes[0]["ministrante_email"] = "pessoa@teste.local"
    assert len(cliente.get("/onboarding/assignments").json()) == 1
    # E a reatribuição grava os dois campos na mesma instrução.
    fonte = inspect.getsource(OnboardingRepositoryMixin.update_onboarding_assignment)
    assert "ministrante = ?" in fonte and "ministrante_email = CASE" in fonte

"""Treinamentos (08/dez/2026): datas opcionais, operação e participantes obrigatórios na criação e módulo
"Apenas documento complementar" (V091). Sem banco: repositório/cursor falsos e dados sintéticos."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

API_DIR = Path(__file__).resolve().parents[1]
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

from rh_api.repositories.onboarding import OnboardingRepositoryMixin
from rh_api.routers import onboarding as rotas
from rh_api.schemas.onboarding import (
    OnboardingTrilhaCreateRequest,
    OnboardingTrilhaItemInput,
    OnboardingTrilhaUpdateRequest,
    TreinamentoWizardCreateRequest,
)

MIGRATIONS = API_DIR.parents[1] / "infra" / "sql" / "migrations"


class _Wizard(OnboardingRepositoryMixin):
    def __init__(self, usuarios_da_operacao=()):
        self.usuarios_da_operacao = list(usuarios_da_operacao)
        self.criadas, self.atribuicoes, self.convites = 0, [], 0

    def create_onboarding_trilha(self, data, *, actor=""):
        self.criadas += 1
        return {"id_trilha": 5, "nome": data["nome"]}

    def _ids_usuarios_das_operacoes(self, operacoes):
        return self.usuarios_da_operacao if operacoes else []

    def start_onboarding(self, id_registro, trilha_id, **dados):
        self.atribuicoes.append(("candidato", id_registro, dados))
        return {"onboarding": {"id_onboarding": len(self.atribuicoes)}}

    def _iniciar_treinamento(self, trilha_id, **dados):
        self.atribuicoes.append(("usuario", dados["id_usuario"], dados))
        return len(self.atribuicoes)

    def _enviar_convite_ministrante(self, **_):
        self.convites += 1


def _payload(**extra):
    return {"nome": "Treino", "id_operacao": 1, "participantes_usuarios": [7], **extra}


def test_sem_data_grava_uma_atribuicao_por_participante_sem_convite():
    repo = _Wizard()
    dados = TreinamentoWizardCreateRequest(
        **_payload(participantes=[3], ministrante_padrao="Pessoa Teste", ministrante_padrao_email="p@example.com")
    ).model_dump()
    assert repo.create_treinamento_wizard(dados)["atribuicoes_criadas"] == 2
    assert [(tipo, ident) for tipo, ident, _ in repo.atribuicoes] == [("candidato", 3), ("usuario", 7)]
    assert all(d["data_prevista"] is None and d["ministrante"] == "Pessoa Teste" for _, _, d in repo.atribuicoes)
    assert repo.convites == 0


def test_operacao_sem_usuario_ativo_nao_cria_treinamento():
    repo = _Wizard()
    with pytest.raises(HTTPException) as erro:
        repo.create_treinamento_wizard(_payload(participantes_usuarios=[], operacoes=["op-vazia"]))
    assert erro.value.status_code == 400 and repo.criadas == 0


@pytest.mark.parametrize("extra", [{"id_operacao": None}, {"participantes_usuarios": []}, {"participantes_usuarios": [], "operacoes": [" "]}])
def test_criacao_exige_operacao_e_participantes(extra):
    with pytest.raises(ValidationError):
        TreinamentoWizardCreateRequest(**_payload(**extra))


class _RepoRota:
    def __init__(self, id_operacao):
        self.id_operacao, self.gravou = id_operacao, False

    def get_onboarding_trilha(self, id_trilha):
        return {"id_trilha": id_trilha, "id_operacao": self.id_operacao}

    def update_onboarding_trilha(self, id_trilha, data, *, actor=""):
        self.gravou = True
        return {"id_trilha": id_trilha}


@pytest.fixture
def sem_acesso(monkeypatch):
    monkeypatch.setattr(rotas, "exigir_trilha_visivel", lambda *a: None)
    monkeypatch.setattr(rotas.acesso_treinamento, "exigir_conteudo", lambda *a: None)
    monkeypatch.setattr(rotas.acesso_treinamento, "exigir_operacao_da_trilha", lambda *a: None)
    monkeypatch.setattr(rotas, "audit_action", lambda *a, **k: None)
    return type("U", (), {"username": "teste"})()


def test_edicao_nao_limpa_a_operacao(sem_acesso):
    repo = _RepoRota(1)
    with pytest.raises(HTTPException):
        rotas.update_onboarding_trilha(9, OnboardingTrilhaUpdateRequest(nome="T"), user=sem_acesso, repository=repo)
    assert not repo.gravou


def test_edicao_de_treinamento_antigo_sem_operacao_continua(sem_acesso):
    repo = _RepoRota(None)
    rotas.update_onboarding_trilha(9, OnboardingTrilhaUpdateRequest(nome="T"), user=sem_acesso, repository=repo)
    assert repo.gravou


def test_criacao_de_trilha_exige_operacao(sem_acesso):
    with pytest.raises(HTTPException) as erro:
        rotas.create_onboarding_trilha(OnboardingTrilhaCreateRequest(nome="T"), user=sem_acesso, repository=None)
    assert erro.value.status_code == 422


class _Cursor:
    def __init__(self, marcado):
        self.marcado = marcado

    def execute(self, sql, *args):
        if "trilhas_onboarding_anexos" in sql:
            nomes = ["id_anexo", "nome_arquivo_original", "tipo_arquivo", "permite_download"]
            self.linhas = [(1, "doc.pdf", "application/pdf", 0)]
        else:
            nomes = ["texto_principal", "subtitulo", "secoes_json", "apenas_documento"]
            self.linhas = [("digitado antes", "sub", None, self.marcado)]
        self.description = [(n,) for n in nomes]

    def fetchall(self):
        return self.linhas


def test_meus_treinamentos_mostra_so_o_documento():
    conteudo = _Wizard()._load_my_training_content(_Cursor(1), 4)
    assert conteudo["apenas_documento"] and conteudo["anexos"][0]["nome_arquivo_original"] == "doc.pdf"
    assert not conteudo["texto_principal"] and not conteudo["subtitulo"]


def test_meus_treinamentos_modulo_comum_nao_muda():
    conteudo = _Wizard()._load_my_training_content(_Cursor(None), 4)
    assert conteudo["texto_principal"] == "digitado antes" and conteudo["anexos"] == []


def test_marcacao_nao_informada_fica_nula_para_preservar_na_edicao():
    assert OnboardingTrilhaItemInput(titulo="M").apenas_documento is None
    itens = OnboardingRepositoryMixin._validate_trilha_input({"nome": "T", "itens": [{"titulo": "M"}, {"titulo": "D", "apenas_documento": True}]})[-1]
    assert [i["apenas_documento"] for i in itens] == [None, 1]


def test_migration_v091_aditiva_com_rollback():
    sql = (MIGRATIONS / "V091__treinamentos_modulo_apenas_documento.sql").read_text(encoding="utf-8")
    assert "COL_LENGTH" in sql and "DROP" not in sql.upper()
    assert (MIGRATIONS / "V091__treinamentos_modulo_apenas_documento.rollback.sql").exists()

"""Treinamentos (V093): prova do participante, resultados e 2ª prova. Sem banco: repositório falso, dados sintéticos."""

from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from fastapi import HTTPException

API_DIR = Path(__file__).resolve().parents[1]
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

from rh_api.auth import AuthenticatedUser
from rh_api.rbac import ROLE_OPERATOR, ROLE_SUPERVISOR, get_role_permissions
from rh_api.repositories import treinamentos_tentativas_schema
from rh_api.services import treinamento_provas as provas

MIGRATIONS = API_DIR.parents[1] / "infra" / "sql" / "migrations"
QUESTOES = [
    {"enunciado": "P1", "pontos": 3, "alternativas": ["A", "B"], "correta": 1},
    {"enunciado": "P2", "pontos": 1, "alternativas": ["A", "B"], "correta": 0},
]


def _usuario(perfil, id_usuario):
    return AuthenticatedUser(
        username=f"u{id_usuario}", nome="Pessoa Teste", perfil=perfil, id_usuario=id_usuario,
        permissions=sorted(get_role_permissions(perfil)),
    )


OPERADOR = _usuario(ROLE_OPERATOR, 10)
SUPERVISOR = _usuario(ROLE_SUPERVISOR, 20)


class _Repo:
    def __init__(self):
        self.agora = datetime(2026, 12, 8, 10, 0)
        self.tentativas: dict[int, dict] = {}
        self.segunda = None
        self.atribuido = 1

    def linhas_provas(self, *, id_usuario=None, id_item=None):
        if id_usuario not in (None, 10):
            return []
        return [{
            "atribuido": self.atribuido, "trilha_item_id": 1, "onboarding_id": 2, "trilha_id": 3, "id_usuario": 10, "id_registro": None,
            "modulo_titulo": "M", "data_modulo": "2026-12-08", "presente": True, "prova_id": 5, "treinamento": "T",
            "id_operacao": None, "nome": "Operador Teste", "nota_minima": 7, "tempo_minutos": 30,
            "questoes_json": json.dumps(QUESTOES), "segunda": self.segunda,
            "tentativas": {n: dict(t) for n, t in self.tentativas.items()},
        }]

    def get_onboarding_trilha(self, id_trilha):
        return {"id_trilha": id_trilha, "id_operacao": None}

    def atribuicoes_para_chamada(self, _id):
        return [{"id_usuario": 10, "id_registro": None}]

    def agora_banco(self):
        return self.agora

    def criar_tentativa(self, id_item, id_onboarding, numero, id_usuario, prova_id, minutos):
        if numero in self.tentativas:
            return None
        self.tentativas[numero] = {"id_tentativa": numero, "numero": numero, "prazo_em": self.agora + timedelta(minutes=minutos),
                                   "respostas_json": None, "enviada_em": None}
        return numero

    def salvar_rascunho(self, id_tentativa, id_usuario, respostas_json, tolerancia):
        self.tentativas[id_tentativa]["respostas_json"] = respostas_json
        return True

    def finalizar_tentativa(self, id_tentativa, respostas_json, pontos, total, nota, motivo):
        t = self.tentativas[id_tentativa]
        if t["enviada_em"]:
            return False
        t.update(respostas_json=respostas_json, pontos=pontos, total=total, nota=nota, motivo=motivo, enviada_em=self.agora)
        return True

    def liberar_segundas(self, pares, disponivel_em, *, actor=""):
        self.segunda = {"disponivel_em": disponivel_em or self.agora}


def _codigo(funcao):
    with pytest.raises(HTTPException) as erro:
        funcao()
    return erro.value.status_code


def test_fluxo_sem_gabarito_ate_nao_haver_tentativa_e_vale_a_maior():
    repo = _Repo()
    aberta = provas.iniciar(repo, OPERADOR, 1, 2)
    assert "correta" not in json.dumps(aberta)
    provas.enviar(repo, OPERADOR, 1, [0, 0], "envio")
    primeiro = provas.meu_resultado(repo, OPERADOR, 1, 2)
    assert primeiro["nota"] == 2.5 and "correta" not in json.dumps(primeiro["questoes"])
    assert _codigo(lambda: provas.iniciar(repo, OPERADOR, 1, 2)) == 409

    provas.liberar_segunda(repo, SUPERVISOR, [(1, 2)], repo.agora + timedelta(days=1))
    assert provas.meus(repo, OPERADOR)["abertas"][0]["agendada"]
    assert _codigo(lambda: provas.iniciar(repo, OPERADOR, 1, 2)) == 409
    repo.agora += timedelta(days=2)
    assert provas.iniciar(repo, OPERADOR, 1, 2)["tentativa"] == 2
    provas.enviar(repo, OPERADOR, 2, [None, 0], "envio")

    final = provas.meu_resultado(repo, OPERADOR, 1, 2)
    assert final["nota"] == 2.5 and final["questoes"][0]["correta"] == 1
    assert len(provas.resultado_individual(repo, SUPERVISOR, 1, 2)["tentativas"]) == 2
    assert _codigo(lambda: provas.liberar_segunda(repo, SUPERVISOR, [(1, 2)], None)) == 409


def test_removido_da_atribuicao_perde_a_prova_aberta_e_mantem_o_historico():
    repo = _Repo()
    repo.atribuido = 0
    assert provas.meus(repo, OPERADOR)["abertas"] == []
    assert _codigo(lambda: provas.iniciar(repo, OPERADOR, 1, 2)) == 409
    repo.atribuido = 1
    provas.iniciar(repo, OPERADOR, 1, 2)
    provas.enviar(repo, OPERADOR, 1, [0, 0], "envio")
    repo.atribuido = 0
    assert provas.meus(repo, OPERADOR)["realizados"][0]["nota"] == 2.5
    assert _codigo(lambda: provas.liberar_segunda(repo, SUPERVISOR, [(1, 2)], None)) == 409


def test_sair_encerra_com_o_rascunho_e_fora_do_prazo_ignora_o_envio():
    repo = _Repo()
    provas.iniciar(repo, OPERADOR, 1, 2)
    provas.salvar_rascunho(repo, OPERADOR, 1, [1, None])
    assert provas.meus(repo, OPERADOR)["realizados"][0]["nota"] == 7.5
    provas.enviar(repo, OPERADOR, 1, [1, 0], "envio")  # já encerrada: não muda
    assert repo.tentativas[1]["nota"] == 7.5 and repo.tentativas[1]["motivo"] == "saida"

    atrasado = _Repo()
    provas.iniciar(atrasado, OPERADOR, 1, 2)
    atrasado.agora += timedelta(minutes=31)
    provas.enviar(atrasado, OPERADOR, 1, [1, 0], "envio")
    assert atrasado.tentativas[1]["nota"] == 0 and atrasado.tentativas[1]["motivo"] == "tempo"


def test_so_o_proprio_e_operador_nao_ve_resultados():
    repo, outro = _Repo(), _usuario(ROLE_OPERATOR, 11)
    assert _codigo(lambda: provas.iniciar(repo, outro, 1, 2)) == 404
    assert _codigo(lambda: provas.enviar(repo, outro, 1, [], "envio")) == 404
    assert _codigo(lambda: provas.resultados(repo, OPERADOR)) == 403
    assert provas.notas_do_operador(repo, OPERADOR, 10) is None


def test_migration_v093_coincide_com_o_gerador():
    arquivo = MIGRATIONS / "V093__treinamentos_tentativas.sql"
    assert arquivo.read_text(encoding="utf-8") == treinamentos_tentativas_schema.render_migration_sql()
    assert (MIGRATIONS / "V093__treinamentos_tentativas.rollback.sql").exists()

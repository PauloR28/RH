"""Quem abre o documento sem download liberado (08/dez/2026). Sem banco: repositório falso e dados sintéticos."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi import HTTPException

API_DIR = Path(__file__).resolve().parents[1]
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

from rh_api.services import treinamento_acesso as acesso

ANEXO = {"trilha_id": 9, "trilha_item_id": 91, "permite_download": False}


class _Repo:
    def __init__(self, apenas_documento=True):
        self.apenas_documento = apenas_documento

    def get_onboarding_trilha(self, id_trilha):
        return {"id_trilha": id_trilha, "id_operacao": 1, "itens": [{"id_item": 91, "apenas_documento": self.apenas_documento}]}

    def ministrantes_da_trilha(self, id_trilha):
        return [{"ministrante": "Pessoa Teste", "ministrante_email": "m@example.com"}]


def _usuario(perfil="funcionario", email="x@example.com", chaves=()):
    return type("U", (), {
        "perfil": perfil, "email": email, "username": email, "nome": "Outra", "id_usuario": 1, "operacoes": frozenset(),
        "has_permission": lambda self, chave: chave in chaves,
    })()


@pytest.fixture(autouse=True)
def _sem_escopo(monkeypatch):
    monkeypatch.setattr(acesso, "usuario_restrito", lambda user: False)


@pytest.mark.parametrize("usuario", [
    _usuario(email="m@example.com"),
    _usuario(chaves=("treinamentos.visualizar",)),
    _usuario(chaves=("treinamentos.presenca",)),
])
def test_ministrante_e_quem_ve_ou_aplica_abrem_documento_do_modulo(usuario):
    acesso.exigir_anexo(_Repo(), usuario, ANEXO)


@pytest.mark.parametrize("usuario,repo", [
    (_usuario(), _Repo()),
    (_usuario(perfil="operador", email="m@example.com"), _Repo()),
    (_usuario(email="m@example.com"), _Repo(apenas_documento=False)),
    (_usuario(chaves=("treinamentos.visualizar",)), _Repo(apenas_documento=False)),
])
def test_demais_continuam_bloqueados(usuario, repo):
    with pytest.raises(HTTPException) as erro:
        acesso.exigir_anexo(repo, usuario, ANEXO)
    assert erro.value.status_code == 403


def test_fora_do_escopo_de_operacao_bloqueia(monkeypatch):
    def fora(*_):
        raise HTTPException(status_code=403)

    monkeypatch.setattr(acesso, "usuario_restrito", lambda user: True)
    monkeypatch.setattr(acesso, "exigir_trilha_visivel", fora)
    with pytest.raises(HTTPException):
        acesso.exigir_anexo(_Repo(), _usuario(email="m@example.com"), ANEXO)

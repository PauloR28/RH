"""Chat, Etapa 3 (V095, 13/dez/2026): quem vê e quem envia por PESSOA, CARGO e EQUIPE, e tirar pessoa do canal."""

from __future__ import annotations

import os

os.environ.setdefault("RH_SESSION_SECRET_KEY", "teste")

import pytest
from fastapi import HTTPException
from test_chat_interno import ADMIN, MIGRATIONS, _Repo, _user, db  # noqa: F401 - `db` é a fixture do banco falso

from rh_api.repositories import chat_acesso_schema as esquema
from rh_api.services import chat_regras as r


@pytest.fixture
def ops(db):  # noqa: F811
    db["usuarios"] = {10: ("ana", "Ana", "Lima", "Supervisora", "supervisor"), 20: ("bia", "Bia", "Souza", "Operadora", "operador"),
                      21: ("caio", "Caio", "Reis", "Operador", "operador"), 22: ("davi", "Davi", "Dias", "Operador", "operador"),
                      30: ("eva", "Eva", "Brava", "Operadora", "operador")}
    db["vinculos"] = {10: ["CRF"], 20: ["CRF"], 21: ["CRF"], 22: ["CRF"], 30: ["BRAVA"]}
    db["equipe_de"] = {21: 7}
    db["equipes"] = {7: "Equipe Manhã"}
    return db


def _op(uid, login, perfil="operador"):
    return _user(perfil, uid=uid, login=login)


def _recusa(codigo, funcao, *args):
    with pytest.raises(HTTPException) as exc:
        funcao(*args)
    assert exc.value.status_code == codigo, exc.value.detail


def _nomes(repo, user):
    return {c["nome"] for c in repo.chat_listar_canais(user)["canais"]}


def test_migration_v095_e_gerada_do_mesmo_ddl():
    assert (MIGRATIONS / "V095__chat_acesso_pessoas_equipes.sql").read_text(encoding="utf-8") == esquema.render_migration_sql()
    assert (MIGRATIONS / "V095__chat_acesso_pessoas_equipes.rollback.sql").read_text(encoding="utf-8") == esquema.render_rollback_sql()
    sql = esquema.render_migration_sql()
    assert all(ord(c) < 128 for c in sql) and "DROP " not in sql.upper() and all(s.lstrip().startswith("IF ") for s in esquema.schema_statements())


def test_regra_pura_pessoa_equipe_e_cargo_valem_juntos():
    canal = {"quem_ve": "[]", "quem_envia": '["supervisor"]', "tipo": "conversa", "ativo": True,
             "acesso": {"ve": {"pessoas": {20}, "equipes": {7}}, "envia": {"pessoas": {20}, "equipes": set()}}}
    assert r.ve_o_canal("operador", canal, r.Quem(20, None))          # escolhida pelo nome
    assert r.ve_o_canal("operador", canal, r.Quem(21, 7))             # pela equipe
    assert not r.ve_o_canal("operador", canal, r.Quem(22, 8))         # fora de tudo
    assert not r.ve_o_canal("operador", canal, None)
    assert r.pode_enviar("operador", canal, r.Quem(20, None)) and not r.pode_enviar("operador", canal, r.Quem(21, 7))
    assert r.pode_enviar("supervisor", {**canal, "quem_ve": '["supervisor"]'}, r.Quem(1, None))  # pelo cargo


def test_validar_aceita_so_pessoas_e_recusa_pessoas_sem_restringir():
    ok = r.validar_canal({"nome": "Time", "quem_ve": [], "ve_pessoas": [20, "21"], "ve_equipes": [7]}, perfis_validos={"operador"})
    assert ok["quem_ve"] == frozenset() and ok["ve_pessoas"] == frozenset({20, 21}) and ok["ve_equipes"] == frozenset({7})
    for dados in ({"nome": "A", "ve_pessoas": [20]},                       # pessoa sem "Só quem eu escolher"
                  {"nome": "A", "quem_ve": []},                            # restrito, mas sem ninguém
                  {"nome": "A", "quem_ve": [], "ve_pessoas": ["x"]},       # id inválido
                  {"nome": "A", "tipo": "comunicados", "quem_ve": None, "quem_envia": []}):
        with pytest.raises(r.ConfigInvalida):
            r.validar_canal(dados, perfis_validos={"operador"})


def test_canal_so_para_pessoas_escolhidas_e_equipe(ops):
    repo = _Repo(ops)
    novo = repo.chat_admin_criar(ADMIN, "CRF", {"nome": "Time", "quem_ve": [], "ve_pessoas": [20], "ve_equipes": [7]})
    assert novo["ve_pessoas"] == [20] and novo["ve_equipes"] == [7]
    assert "Time" in _nomes(repo, _op(20, "bia"))            # escolhida pelo nome
    assert "Time" in _nomes(repo, _op(21, "caio"))           # pela equipe (id 7)
    assert "Time" not in _nomes(repo, _op(22, "davi"))       # nem nome nem equipe: o canal nem aparece
    assert "Time" not in _nomes(repo, _op(10, "ana", "supervisor"))
    assert next(c for c in repo.chat_listar_canais(_op(20, "bia"))["canais"] if c["nome"] == "Time")["pessoas"] == 2


def test_pessoa_ou_equipe_de_outra_operacao_e_recusada(ops):
    repo = _Repo(ops)
    _recusa(422, repo.chat_admin_criar, ADMIN, "CRF", {"nome": "X", "quem_ve": [], "ve_pessoas": [30]})   # Eva é da BRAVA
    _recusa(422, repo.chat_admin_criar, ADMIN, "CRF", {"nome": "X", "quem_ve": [], "ve_equipes": [99]})


def test_quem_envia_escolhido_precisa_ver_o_canal(ops):
    repo = _Repo(ops)
    _recusa(422, repo.chat_admin_criar, ADMIN, "CRF", {"nome": "Y", "quem_ve": [], "ve_pessoas": [20], "quem_envia": [], "envia_pessoas": [22]})
    canal = repo.chat_admin_criar(ADMIN, "CRF", {"nome": "Equipe avisa", "tipo": "comunicados", "quem_ve": [], "ve_pessoas": [20, 22],
                                                 "quem_envia": [], "envia_pessoas": [20]})
    assert [c for c in repo.chat_listar_canais(_op(20, "bia"))["canais"] if c["nome"] == "Equipe avisa"][0]["pode_enviar"] is True
    assert [c for c in repo.chat_listar_canais(_op(22, "davi"))["canais"] if c["nome"] == "Equipe avisa"][0]["pode_enviar"] is False
    assert repo.chat_enviar(_op(20, "bia"), canal["id"], "Aviso!")["texto"] == "Aviso!"
    _recusa(403, repo.chat_enviar, _op(22, "davi"), canal["id"], "Eu também")


def test_tirar_pessoa_faz_o_canal_sumir_para_ela_e_so_vale_para_escolhida(ops):
    repo = _Repo(ops)
    canal = repo.chat_admin_criar(ADMIN, "CRF", {"nome": "Time", "quem_ve": [], "ve_pessoas": [20], "ve_equipes": [7]})
    lista = {p["id"]: p for p in repo.chat_admin_pessoas_do_canal(ADMIN, canal["id"])["pessoas"]}
    assert set(lista) == {20, 21} and lista[20]["como"] == "Escolhida" and lista[20]["pode_tirar"] and not lista[21]["pode_tirar"]
    _recusa(409, repo.chat_admin_tirar_pessoa, ADMIN, canal["id"], 21)   # entra pela equipe
    repo.chat_admin_tirar_pessoa(ADMIN, canal["id"], 20)
    assert "Time" not in _nomes(repo, _op(20, "bia")) and "Time" in _nomes(repo, _op(21, "caio"))
    _recusa(404, repo.chat_enviar, _op(20, "bia"), canal["id"], "ainda aqui?")


def test_cargos_so_os_da_operacao_mais_administrador(ops):
    ops["pessoas"] = {("CRF", "supervisor"): 1, ("CRF", "operador"): 3}
    dados = _Repo(ops).chat_admin_canais(ADMIN, "CRF")
    ids = {p["id"] for p in dados["perfis"]}
    assert {"supervisor", "operador", "administrador"} <= ids and not ids & {"qualidade", "tecnico_pleno"}  # sem cargos que não existem aqui
    assert {p["id"] for p in dados["pessoas"]} == {10, 20, 21, 22} and dados["equipes"] == [{"id": 7, "nome": "Equipe Manhã", "pessoas": 1}]


def test_rotas_novas_estao_registradas():
    from rh_api.routers.chat import router

    rotas = {(m, p.path) for p in router.routes if hasattr(p, "methods") for m in p.methods}
    assert ("GET", "/chat/admin/canais/{id_canal}/pessoas") in rotas and ("DELETE", "/chat/admin/canais/{id_canal}/pessoas/{id_usuario}") in rotas

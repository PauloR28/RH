"""Chat, Etapa 5c (V096, 13/dez/2026): marcar pessoas com @ — só quem vê o canal; o texto não muda; a tabela guarda quem foi marcado."""

from __future__ import annotations

import os

os.environ.setdefault("RH_SESSION_SECRET_KEY", "teste")

from test_chat_acesso_pessoas import _op, _recusa, ops  # noqa: F401 - `ops` é a fixture com pessoas e equipes
from test_chat_interno import ADMIN, MIGRATIONS, _Cursor, _Repo, db  # noqa: F401

from rh_api.repositories import chat_mencoes_schema as esquema


def test_migration_v096_e_a_mesma_do_bootstrap():
    assert (MIGRATIONS / "V096__chat_mencoes.sql").read_text(encoding="utf-8") == esquema.render_migration_sql()
    assert (MIGRATIONS / "V096__chat_mencoes.rollback.sql").read_text(encoding="utf-8") == esquema.render_rollback_sql()
    assert "chat_mensagem_mencoes" in esquema.render_migration_sql() and "IF OBJECT_ID" in esquema.render_migration_sql()


def test_lista_do_arroba_traz_so_quem_ve_o_canal_e_nao_inclui_a_propria_pessoa(ops):  # noqa: F811
    repo = _Repo(ops)
    ids = {p["id"] for p in repo.chat_pessoas_marcaveis(_op(20, "bia"), 1)["pessoas"]}
    assert ids == {10, 21, 22}  # Geral da CRF: todos da operação, menos eu (20) e a Eva (30, da BRAVA)


def test_lista_do_arroba_respeita_canal_com_pessoas_escolhidas(ops):  # noqa: F811
    repo = _Repo(ops)
    canal = repo.chat_admin_criar(ADMIN, "CRF", {"nome": "Time", "quem_ve": [], "ve_pessoas": [20, 22]})
    assert {p["id"] for p in repo.chat_pessoas_marcaveis(_op(20, "bia"), canal["id"])["pessoas"]} == {22}


def test_marcar_grava_so_quem_ve_ignora_repetida_e_a_si_mesma(ops):  # noqa: F811
    repo = _Repo(ops)
    msg = repo.chat_enviar(_op(20, "bia"), 1, "@Ana Lima olha isso", mencoes=[10, 10, 20])
    assert ops["gravadas"] == [(msg["id"], 10)]


def test_marcar_quem_nao_ve_o_canal_e_recusado(ops):  # noqa: F811
    repo = _Repo(ops)
    _recusa(422, repo.chat_enviar, _op(20, "bia"), 1, "oi @Eva", None, None, "", [30])  # Eva é da BRAVA
    canal = repo.chat_admin_criar(ADMIN, "CRF", {"nome": "Time", "quem_ve": [], "ve_pessoas": [20, 22]})
    _recusa(422, repo.chat_enviar, _op(20, "bia"), canal["id"], "oi @Caio", None, None, "", [21])  # Caio não vê o "Time"
    assert not ops.get("gravadas")


def test_no_maximo_dez_marcacoes(ops):  # noqa: F811
    repo = _Repo(ops)
    ops["usuarios"].update({100 + i: (f"u{i}", "U", str(i), "Operador", "operador") for i in range(12)})
    ops["vinculos"].update({100 + i: ["CRF"] for i in range(12)})
    _recusa(422, repo.chat_enviar, _op(20, "bia"), 1, "todo mundo", None, None, "", [100 + i for i in range(11)])


def test_saida_da_mensagem_traz_os_marcados():
    ops_db = {"mencoes": [(5, 10, "Ana", "Lima", "ana")]}
    cursor = _Cursor(ops_db)
    mensagens = [{"id": 5, "apagada": False}, {"id": 6, "apagada": False}, {"id": 7, "apagada": True}]
    _Repo._chat_anexar_mencoes(cursor, mensagens)
    assert [m["id"] for m in mensagens[0]["mencoes"]] == [10] and "LIMA" in mensagens[0]["mencoes"][0]["nome"].upper()
    assert mensagens[1]["mencoes"] == [] and mensagens[2]["mencoes"] == []


def test_rota_dos_marcaveis_esta_registrada():
    from rh_api.routers.chat import router

    rotas = {(m, p.path) for p in router.routes if hasattr(p, "methods") for m in p.methods}
    assert ("GET", "/chat/canais/{id_canal}/marcaveis") in rotas



def test_avatar_so_passa_o_codigo_valido_e_vai_nas_mensagens_e_na_lista_do_arroba(ops):  # noqa: F811
    ops["avatares"] = {10: "avatar-03", 21: "../../etc/passwd", 22: ""}
    ops["avatares_login"] = {"bia": "avatar-11", "ana": "http://x/y.png"}
    repo = _Repo(ops)
    lista = {p["id"]: p["avatar"] for p in repo.chat_pessoas_marcaveis(_op(20, "bia"), 1)["pessoas"]}
    assert lista == {10: "avatar-03", 21: "", 22: ""}  # código fora do padrão avatar-01..40 nunca sai do servidor
    msg = repo.chat_enviar(_op(20, "bia"), 1, "oi")
    assert msg["autor_avatar"] == "avatar-11"
    mensagens = [{"autor_login": "ana"}, {"autor_login": "bia"}]
    _Repo._chat_anexar_avatares(_Cursor(ops), mensagens)
    assert [m["autor_avatar"] for m in mensagens] == ["", "avatar-11"]

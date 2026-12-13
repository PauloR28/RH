# ruff: noqa: F811  (fixtures do pytest importadas e usadas como argumento)
"""Chat interno: isolamento por operação ativa (07/12/2026). O chat mostra e aceita SÓ a operação escolhida no seletor do
Conecta, para todos (inclusive Gestor, Administrador e quem tem várias operações), sempre dentro do escopo da pessoa.
Duas operações sintéticas (DAVITA e CRF); banco falso do test_chat_interno."""

from __future__ import annotations

import os

os.environ.setdefault("RH_SESSION_SECRET_KEY", "teste")

import asyncio
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from test_chat_interno import _PDF, _canal, _msg, _Repo, _user, db  # noqa: F401 - `db` é a fixture do banco falso

from rh_api.services import chat_anexos as anx

DAVITA, CRF = "DAVITA", "CRF"
C_DAV_GERAL, C_DAV_AVISOS, C_CRF_GERAL, C_CRF_AVISOS = 1, 2, 3, 4

SO_DAVITA = _user("supervisor", uid=10, login="davi")
SO_CRF = _user("supervisor", uid=11, login="cris")
AMBAS = _user("supervisor", uid=12, login="duda")
GESTOR = _user("gestor", uid=13, login="geni")
ADMIN = _user("administrador", uid=14, login="adm", perms=("chat.usar", "chat.administrar"))
TODOS = {"so_davita": SO_DAVITA, "so_crf": SO_CRF, "ambas": AMBAS, "gestor": GESTOR, "admin": ADMIN}


@pytest.fixture
def iso(db):
    db["unidades"] = [(CRF, "CRF"), (DAVITA, "Davita")]
    db["vinculos"] = {10: [DAVITA], 11: [CRF], 12: [DAVITA, CRF], 13: [DAVITA, CRF], 14: [], 20: [DAVITA], 21: [CRF]}
    db["canais"] = [_canal(C_DAV_GERAL, DAVITA, "Geral", padrao=True), _canal(C_DAV_AVISOS, DAVITA, "Avisos"),
                    _canal(C_CRF_GERAL, CRF, "Geral", padrao=True), _canal(C_CRF_AVISOS, CRF, "Avisos")]
    db["usuarios"] = {10: ("davi", "Davi", "Dias", "Supervisor", "supervisor"), 11: ("cris", "Cris", "Cruz", "Supervisor", "supervisor"),
                      12: ("duda", "Duda", "Dantas", "Supervisor", "supervisor"), 13: ("geni", "Geni", "Gomes", "Gestor", "gestor"),
                      20: ("otavio", "Otávio", "Dias", "Operador", "operador"), 21: ("olga", "Olga", "Cruz", "Operadora", "operador")}
    db["regras"] = {DAVITA: "livre", CRF: "livre"}
    db["pessoas"] = {(DAVITA, "supervisor"): 2, (CRF, "supervisor"): 2}
    db["mensagens"] = [_msg(1, canal=C_DAV_GERAL, autor="otavio"), _msg(2, canal=C_CRF_GERAL, autor="olga")]
    return db


def _ids(listagem):
    return {c["id"] for c in listagem["canais"]}


# ------------------------------------------------------------------ listar canais
@pytest.mark.parametrize("nome", list(TODOS))
def test_listar_so_devolve_a_operacao_ativa(iso, nome):
    repo, user = _Repo(iso), TODOS[nome]
    if nome in ("so_davita", "ambas", "gestor", "admin"):
        assert _ids(repo.chat_listar_canais(user, DAVITA)) == {C_DAV_GERAL, C_DAV_AVISOS}
    if nome in ("so_crf", "ambas", "gestor", "admin"):
        assert _ids(repo.chat_listar_canais(user, CRF)) == {C_CRF_GERAL, C_CRF_AVISOS}


@pytest.mark.parametrize("nome", ["ambas", "gestor", "admin"])
def test_sem_operacao_ativa_quem_tem_varias_nao_recebe_canal_de_nenhuma(iso, nome):
    repo, user = _Repo(iso), TODOS[nome]
    assert repo.chat_listar_canais(user)["canais"] == []
    assert repo.chat_ids_canais(user) == []


def test_sem_operacao_ativa_quem_tem_uma_so_continua_vendo_a_sua(iso):
    repo = _Repo(iso)
    assert _ids(repo.chat_listar_canais(SO_DAVITA)) == {C_DAV_GERAL, C_DAV_AVISOS}
    assert _ids(repo.chat_listar_canais(SO_CRF)) == {C_CRF_GERAL, C_CRF_AVISOS}


def test_operacao_fora_do_escopo_e_404_mesmo_enviada_pelo_navegador(iso):
    repo = _Repo(iso)
    for user, fora in ((SO_DAVITA, CRF), (SO_CRF, DAVITA), (SO_DAVITA, "INEXISTENTE")):
        with pytest.raises(HTTPException) as exc:
            repo.chat_listar_canais(user, fora)
        assert exc.value.status_code == 404
        with pytest.raises(HTTPException):
            repo.chat_ids_canais(user, fora)


def test_nome_da_operacao_nao_diferencia_maiuscula(iso):
    assert _ids(_Repo(iso).chat_listar_canais(SO_DAVITA, "davita")) == {C_DAV_GERAL, C_DAV_AVISOS}


# ------------------------------------------------------------------ mensagens, envio, lido
@pytest.mark.parametrize("nome", ["ambas", "gestor", "admin"])
def test_mensagens_so_do_canal_da_operacao_ativa(iso, nome):
    repo, user = _Repo(iso), TODOS[nome]
    assert [m["id"] for m in repo.chat_mensagens(user, C_DAV_GERAL, operacao=DAVITA)["mensagens"]] == [1]
    for canal, op in ((C_CRF_GERAL, DAVITA), (C_DAV_GERAL, CRF)):  # canal da outra operação: 404
        with pytest.raises(HTTPException) as exc:
            repo.chat_mensagens(user, canal, operacao=op)
        assert exc.value.status_code == 404


@pytest.mark.parametrize("nome", list(TODOS))
def test_enviar_para_canal_de_outra_operacao_e_recusado_e_nada_e_gravado(iso, nome):
    repo, user = _Repo(iso), TODOS[nome]
    antes = len(iso["mensagens"])
    # a pessoa está na DAVITA (ou, quem tem as 2, com a DAVITA ativa) e tenta escrever no canal da CRF
    ativa, canal_fora = (DAVITA, C_CRF_GERAL) if nome != "so_crf" else (CRF, C_DAV_GERAL)
    with pytest.raises(HTTPException) as exc:
        repo.chat_enviar(user, canal_fora, "oi", operacao=ativa)
    assert exc.value.status_code in (404, 409)
    with pytest.raises(HTTPException):
        repo.chat_enviar(user, canal_fora, "", anexo=("escala.pdf", _PDF), operacao=ativa)
    assert len(iso["mensagens"]) == antes


def test_enviar_no_canal_da_operacao_ativa_funciona_e_sem_operacao_com_varias_recusa(iso):
    repo = _Repo(iso)
    assert repo.chat_enviar(AMBAS, C_CRF_GERAL, "oi CRF", operacao=CRF)["id_canal"] == C_CRF_GERAL
    assert repo.chat_enviar(GESTOR, C_DAV_GERAL, "oi Davita", operacao=DAVITA)["id_canal"] == C_DAV_GERAL
    for user in (AMBAS, GESTOR, ADMIN):
        with pytest.raises(HTTPException) as exc:  # sem operação ativa informada, nunca "adivinha" o canal
            repo.chat_enviar(user, C_CRF_GERAL, "oi")
        assert exc.value.status_code == 404


def test_marcar_lido_so_na_operacao_ativa(iso):
    repo = _Repo(iso)
    assert repo.chat_marcar_lido(GESTOR, C_DAV_GERAL, None, DAVITA)["id_canal"] == C_DAV_GERAL
    with pytest.raises(HTTPException) as exc:
        repo.chat_marcar_lido(GESTOR, C_CRF_GERAL, None, DAVITA)
    assert exc.value.status_code == 404
    assert (GESTOR.username, C_CRF_GERAL) not in iso["leitura"]


# ------------------------------------------------------------------ anexo/download
def test_anexo_so_baixa_com_a_operacao_do_canal_ativa(iso):
    repo = _Repo(iso)
    repo.chat_enviar(AMBAS, C_CRF_GERAL, "", anexo=("escala.pdf", _PDF), operacao=CRF)
    repo.chat_anexo_analisar(1, analisar=lambda _c: anx.ResultadoAnalise("liberado", "ok"))
    dados = repo.chat_anexo_para_baixar(AMBAS, 1, CRF)
    dados["arquivo"].close()
    for user in (AMBAS, GESTOR, ADMIN):
        with pytest.raises(HTTPException) as exc:  # a pessoa trocou para a DAVITA: o anexo da CRF não abre
            repo.chat_anexo_para_baixar(user, 1, DAVITA)
        assert exc.value.status_code == 404
    with pytest.raises(HTTPException) as exc:
        repo.chat_anexo_para_baixar(SO_DAVITA, 1, DAVITA)
    assert exc.value.status_code == 404


# ------------------------------------------------------------------ editar e curtir
def test_editar_so_na_operacao_ativa(iso):
    repo = _Repo(iso)
    msg = repo.chat_enviar(AMBAS, C_CRF_GERAL, "texto", operacao=CRF)
    with pytest.raises(HTTPException) as exc:
        repo.chat_editar(AMBAS, msg["id"], "outro", DAVITA)
    assert exc.value.status_code == 404
    assert repo.chat_editar(AMBAS, msg["id"], "outro", CRF)["texto"] == "outro"


def test_curtir_so_na_operacao_ativa(iso):
    repo = _Repo(iso)
    with pytest.raises(HTTPException) as exc:  # mensagem 2 é da CRF
        repo.chat_curtir(AMBAS, 2, True, DAVITA)
    assert exc.value.status_code == 404
    assert repo.chat_curtir(AMBAS, 2, True, CRF)["curti"] is True
    with pytest.raises(HTTPException):
        repo.chat_curtir(AMBAS, 2, False, DAVITA)
    assert iso["curtidas"][(2, "duda")]["ativo"] is True  # a tentativa na outra operação não mexeu


# ------------------------------------------------------------------ relatório de leitura / CSV
def test_relatorio_de_leitura_so_da_operacao_ativa(iso):
    repo = _Repo(iso)
    assert repo.chat_relatorio_leitura(ADMIN, 2, CRF)["canal"]["id"] == C_CRF_GERAL
    for user in (ADMIN, AMBAS):
        with pytest.raises(HTTPException) as exc:
            repo.chat_relatorio_leitura(user, 2, DAVITA)
        assert exc.value.status_code in (403, 404)


# ------------------------------------------------------------------ busca
@pytest.mark.parametrize("nome", ["ambas", "gestor", "admin"])
def test_busca_so_devolve_a_operacao_ativa(iso, nome):
    repo, user = _Repo(iso), TODOS[nome]
    recente = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=1)  # a busca só olha os últimos 30 dias
    iso["mensagens"] = [_msg(1, canal=C_DAV_GERAL, criado=recente), _msg(2, canal=C_CRF_GERAL, criado=recente)]  # os dois textos contêm "msg"
    davita = repo.chat_buscar(user, "msg", operacao=DAVITA)
    assert [x["id"] for x in davita["resultados"]] == [1]
    crf = repo.chat_buscar(user, "msg", operacao=CRF)
    assert [x["id"] for x in crf["resultados"]] == [2]
    assert repo.chat_buscar(user, "msg")["resultados"] == []  # sem operação, com várias: nada
    # pedir o canal da outra operação explicitamente também não acha nada
    assert repo.chat_buscar(user, "msg", canal=C_CRF_GERAL, operacao=DAVITA)["resultados"] == []


def test_abrir_no_ponto_da_mensagem_respeita_a_operacao(iso):
    repo = _Repo(iso)
    assert repo.chat_mensagens_em_volta(GESTOR, C_DAV_GERAL, 1, DAVITA)["id_canal"] == C_DAV_GERAL
    with pytest.raises(HTTPException) as exc:
        repo.chat_mensagens_em_volta(GESTOR, C_CRF_GERAL, 2, DAVITA)
    assert exc.value.status_code == 404


# ------------------------------------------------------------------ não lidas e pendentes
def test_nao_lidas_e_pendentes_so_da_operacao_ativa(iso):
    repo = _Repo(iso)
    iso["mensagens"] = [_msg(1, canal=C_DAV_GERAL), _msg(2, canal=C_CRF_GERAL), _msg(3, canal=C_CRF_GERAL)]
    davita = repo.chat_listar_canais(AMBAS, DAVITA)
    crf = repo.chat_listar_canais(AMBAS, CRF)
    assert {c["id"]: c["nao_lidas"] for c in davita["canais"]}[C_DAV_GERAL] == 1
    assert C_CRF_GERAL not in {c["id"] for c in davita["canais"]}
    assert {c["id"]: c["nao_lidas"] for c in crf["canais"]}[C_CRF_GERAL] == 2
    assert C_DAV_GERAL not in {c["id"] for c in crf["canais"]}


# ------------------------------------------------------------------ tempo real
@pytest.mark.parametrize("nome", ["ambas", "gestor", "admin"])
def test_ids_de_canais_do_tempo_real_so_da_operacao_ativa(iso, nome):
    repo, user = _Repo(iso), TODOS[nome]
    assert set(repo.chat_ids_canais(user, DAVITA)) == {C_DAV_GERAL, C_DAV_AVISOS}
    assert set(repo.chat_ids_canais(user, CRF)) == {C_CRF_GERAL, C_CRF_AVISOS}


def test_websocket_reassina_so_os_canais_da_nova_operacao_e_fecha_se_fora_do_escopo(iso, monkeypatch):
    from rh_api.main import app
    from rh_api.routers import chat as rota

    monkeypatch.setattr(rota, "usuario_do_token", lambda token: AMBAS)
    monkeypatch.setattr(rota, "get_repository", lambda: _Repo(iso))
    cli = TestClient(app)
    with cli.websocket_connect("/chat/ws") as ws:
        ws.send_json({"tipo": "auth", "token": "x", "operacao": DAVITA})
        assert set(ws.receive_json()["canais"]) == {C_DAV_GERAL, C_DAV_AVISOS}
        ws.send_json({"tipo": "sync", "operacao": CRF})
        ws.send_json({"tipo": "ping"})
        assert ws.receive_json() == {"tipo": "pong"}
        (conexao,) = [c for c in rota.hub._conexoes if c.usuario == "duda"]
        assert conexao.canais == frozenset({C_CRF_GERAL, C_CRF_AVISOS})
    # sem operação, quem tem duas não recebe canal nenhum: a conexão é fechada
    with cli.websocket_connect("/chat/ws") as ws:
        ws.send_json({"tipo": "auth", "token": "x"})
        with pytest.raises(Exception):
            ws.receive_json()


def test_evento_so_chega_a_quem_assinou_a_operacao_do_canal():
    from rh_api.services.chat_hub import ChatHub, Conexao

    class Socket:
        def __init__(self):
            self.recebidos = []

        async def send_json(self, evento):
            self.recebidos.append(evento)

    hub, davita, crf = ChatHub(), Socket(), Socket()

    async def roda():
        await hub.entrar(Conexao(socket=davita, usuario="duda", canais=frozenset({C_DAV_GERAL})))
        await hub.entrar(Conexao(socket=crf, usuario="gil", canais=frozenset({C_CRF_GERAL})))
        await hub.publicar(C_CRF_GERAL, {"tipo": "mensagem"})

    asyncio.run(roda())
    assert davita.recebidos == [] and crf.recebidos == [{"tipo": "mensagem"}]


# ------------------------------------------------------------------ DM
def test_dm_so_na_operacao_ativa(iso):
    repo = _Repo(iso)
    # Duda tem as duas operações: com a DAVITA ativa só vê (e só abre DM com) gente da DAVITA
    assert {p["id"] for p in repo.chat_dm_pessoas(AMBAS, DAVITA)["pessoas"]} == {10, 13, 20}
    assert {p["id"] for p in repo.chat_dm_pessoas(AMBAS, CRF)["pessoas"]} == {11, 13, 21}
    assert repo.chat_dm_pessoas(AMBAS)["pessoas"] == []  # sem operação: nenhuma
    dm = repo.chat_dm_abrir(AMBAS, 20, None, DAVITA)
    assert dm["unidade"] == DAVITA
    with pytest.raises(HTTPException) as exc:  # Olga é da CRF e a DAVITA está ativa
        repo.chat_dm_abrir(AMBAS, 21, None, DAVITA)
    assert exc.value.status_code == 403
    # a DM da DAVITA some da lista e do tempo real quando a CRF fica ativa
    assert [d["id"] for d in repo.chat_listar_canais(AMBAS, DAVITA)["diretas"]] == [dm["id"]]
    assert repo.chat_listar_canais(AMBAS, CRF)["diretas"] == []
    assert dm["id"] in repo.chat_ids_canais(AMBAS, DAVITA) and dm["id"] not in repo.chat_ids_canais(AMBAS, CRF)
    with pytest.raises(HTTPException) as fora:
        repo.chat_mensagens(AMBAS, dm["id"], operacao=CRF)
    assert fora.value.status_code == 404
    with pytest.raises(HTTPException):
        repo.chat_enviar(AMBAS, dm["id"], "oi", operacao=CRF)


def test_gestor_e_admin_tambem_nao_recebem_dm_de_outra_operacao(iso):
    repo = _Repo(iso)
    dm = repo.chat_dm_abrir(GESTOR, 20, None, DAVITA)
    assert dm["id"] not in repo.chat_ids_canais(GESTOR, CRF)
    assert repo.chat_dm_pessoas(ADMIN, DAVITA)["pessoas"] == []  # DM exige vínculo, como antes


# ------------------------------------------------------------------ rotas: o cabeçalho do seletor chega ao repositório
def test_rotas_repassam_o_cabecalho_da_operacao_ativa(monkeypatch):
    from rh_api.dependencies import get_current_user, get_repository
    from rh_api.main import app

    vistos = []

    class Repo:
        def chat_listar_canais(self, _u, operacao=""):
            vistos.append(("canais", operacao))
            return {"canais": []}

        def chat_mensagens(self, _u, id_canal, antes_de=None, limite=None, operacao=""):
            vistos.append(("mensagens", operacao))
            return {"id_canal": id_canal, "mensagens": [], "tem_mais": False}

        def chat_buscar(self, _u, termo, canal=None, antes_de=None, desde=None, operacao="", dias=None, por_pagina=None):
            vistos.append(("busca", operacao))
            return {"termo": termo, "resultados": [], "proximo": None}

    app.dependency_overrides[get_current_user] = lambda: AMBAS
    app.dependency_overrides[get_repository] = lambda: Repo()
    try:
        cli = TestClient(app)
        cab = {"X-Conecta-Operacao": "CRF"}
        assert cli.get("/chat/canais", headers=cab).status_code == 200
        assert cli.get("/chat/canais/3/mensagens", headers=cab).status_code == 200
        assert cli.get("/chat/busca?q=oi", headers=cab).status_code == 200
        assert cli.get("/chat/canais").status_code == 200  # sem cabeçalho: vazio (o repositório decide)
    finally:
        app.dependency_overrides.clear()
    assert vistos == [("canais", "CRF"), ("mensagens", "CRF"), ("busca", "CRF"), ("canais", "")]

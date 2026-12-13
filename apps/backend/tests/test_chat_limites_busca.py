# ruff: noqa: F811  (fixtures do pytest importadas e usadas como argumento)
"""Chat interno (07/12/2026): limites de envio (429), Origin e conexões do WebSocket, e janela da busca (30 dias + ampliar)."""

from __future__ import annotations

import os

os.environ.setdefault("RH_SESSION_SECRET_KEY", "teste")

from contextlib import ExitStack
from datetime import datetime, timedelta

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from test_chat_interno import SUP, _msg_texto, _Repo, _user, cliente, db  # noqa: F401 - fixtures do banco falso e do /chat/ws

from rh_api.services import chat_limites as lim


@pytest.fixture(autouse=True)
def _zerar_limites():
    lim.reiniciar()
    yield
    lim.reiniciar()


# ------------------------------------------------------------------ limite de envio
def test_31a_mensagem_no_minuto_vira_429_com_mensagem_curta():
    for _ in range(30):
        lim.conferir_envio("ana", agora=100.0)
    with pytest.raises(HTTPException) as exc:
        lim.conferir_envio("ana", agora=130.0)
    assert exc.value.status_code == 429 and exc.value.detail == "Muitas mensagens em pouco tempo. Aguarde alguns segundos."
    assert int(exc.value.headers["Retry-After"]) >= 1
    lim.conferir_envio("bia", agora=130.0)  # o limite é por pessoa


def test_janela_renova_e_o_6o_anexo_no_minuto_e_recusado():
    for i in range(5):
        lim.conferir_envio("ana", anexo=True, agora=10.0 + i)
    with pytest.raises(HTTPException) as exc:
        lim.conferir_envio("ana", anexo=True, agora=20.0)
    assert exc.value.status_code == 429
    lim.conferir_envio("ana", agora=20.0)  # texto puro ainda passa (só o limite de anexos estourou)
    lim.conferir_envio("ana", anexo=True, agora=71.0)  # os 5 primeiros saíram da janela de 60 s


def test_recusa_nao_consome_cota():
    for i in range(5):
        lim.conferir_envio("ana", anexo=True, agora=0.0)
    for _ in range(3):
        with pytest.raises(HTTPException):
            lim.conferir_envio("ana", anexo=True, agora=1.0)
    assert len(lim._registros[("ana", "mensagem")]) == 5


def test_entradas_velhas_sao_limpas():
    lim.conferir_envio("ana", agora=0.0)
    lim.conferir_envio("bia", agora=500.0)  # varredura: a fila vazia da Ana some
    assert ("ana", "mensagem") not in lim._registros


def test_rotas_de_envio_devolvem_429(monkeypatch):
    from rh_api.dependencies import get_current_user, get_repository
    from rh_api.main import app

    class Repo:
        def chat_enviar(self, _u, id_canal, texto, responde_a=None, anexo=None, operacao="", mencoes=None):
            return {"id": 1, "id_canal": id_canal, "texto": texto, "anexo": None}

    app.dependency_overrides[get_current_user] = lambda: _user("supervisor", uid=10)
    app.dependency_overrides[get_repository] = lambda: Repo()
    try:
        cli = TestClient(app)
        for _ in range(30):
            assert cli.post("/chat/canais/1/mensagens", json={"texto": "oi"}).status_code == 200
        r = cli.post("/chat/canais/1/mensagens", json={"texto": "oi"})
        assert r.status_code == 429 and r.json()["message"] == lim.MENSAGEM_LIMITE
        lim.reiniciar()
        arq = {"arquivo": ("a.pdf", b"%PDF-1.4", "application/pdf")}
        assert [cli.post("/chat/canais/1/mensagens/anexo", files=arq).status_code for _ in range(6)] == [200] * 5 + [429]
    finally:
        app.dependency_overrides.clear()


# ------------------------------------------------------------------ WebSocket: Origin e conexões
class _Cfg:
    cors_allow_origins = ["https://conecta.exemplo.com"]


def _recusado(cli, **kw):
    with pytest.raises(WebSocketDisconnect) as exc:
        with cli.websocket_connect("/chat/ws", **kw) as ws:
            ws.send_json({"tipo": "auth", "token": "valido"})
            ws.receive_json()
    return exc.value.code


def test_origin_fora_da_lista_e_recusada_e_a_permitida_ou_ausente_entra(cliente, monkeypatch):
    from rh_api.routers import chat as rota

    monkeypatch.setattr(rota, "get_settings", lambda: _Cfg())
    assert _recusado(cliente, headers={"origin": "https://malicioso.example"}) == rota.FECHA_SEM_PERMISSAO
    for cab in ({"origin": "https://conecta.exemplo.com"}, {"origin": "http://testserver"}, {}):  # lista, mesma origem, sem Origin
        with cliente.websocket_connect("/chat/ws", headers=cab) as ws:
            ws.send_json({"tipo": "auth", "token": "valido"})
            assert ws.receive_json()["tipo"] == "pronto"


def test_sexta_conexao_da_mesma_pessoa_e_recusada_e_as_abertas_continuam(cliente):
    from rh_api.routers import chat as rota

    with ExitStack() as pilha:
        abertas = []
        for _ in range(rota.MAX_CONEXOES_POR_USUARIO):
            ws = pilha.enter_context(cliente.websocket_connect("/chat/ws"))
            ws.send_json({"tipo": "auth", "token": "valido"})
            assert ws.receive_json()["tipo"] == "pronto"
            abertas.append(ws)
        assert _recusado(cliente) == rota.FECHA_LIMITE
        abertas[0].send_json({"tipo": "ping"})
        assert abertas[0].receive_json() == {"tipo": "pong"}
    # ao fechar as abertas, a pessoa volta a conseguir conectar
    with cliente.websocket_connect("/chat/ws") as ws:
        ws.send_json({"tipo": "auth", "token": "valido"})
        assert ws.receive_json()["tipo"] == "pronto"


# ------------------------------------------------------------------ busca: janela de 30 dias e ampliação
def _ids(resp):
    return [r["id"] for r in resp["resultados"]]


def test_busca_padrao_so_30_dias_e_amplia_com_dias(db):
    agora = datetime.now()
    db["mensagens"] = [
        _msg_texto(1, 1, "escala de ontem", quando=agora - timedelta(days=1)),
        _msg_texto(2, 1, "escala de 45 dias", quando=agora - timedelta(days=45)),
        _msg_texto(3, 1, "escala de 200 dias", quando=agora - timedelta(days=200)),
        _msg_texto(4, 1, "escala de 3 anos", quando=agora - timedelta(days=1100)),
    ]
    repo, user = _Repo(db), _user(**SUP)
    padrao = repo.chat_buscar(user, "escala")
    assert _ids(padrao) == [1] and padrao["limitado"] is True and padrao["dias"] == 30
    assert _ids(repo.chat_buscar(user, "escala", dias=90)) == [2, 1]
    assert _ids(repo.chat_buscar(user, "escala", dias=365)) == [3, 2, 1]
    tudo = repo.chat_buscar(user, "escala", dias=0)
    assert _ids(tudo) == [4, 3, 2, 1] and tudo["limitado"] is False


def test_busca_recusa_periodo_invalido_e_limita_a_pagina_a_50(db):
    db["mensagens"] = [_msg_texto(i, 1, f"plantão {i}") for i in range(1, 121)]
    repo, user = _Repo(db), _user(**SUP)
    for ruim in (7, -1, 9999):
        with pytest.raises(HTTPException) as exc:
            repo.chat_buscar(user, "plantao", dias=ruim)
        assert exc.value.status_code == 422
    assert len(repo.chat_buscar(user, "plantao", por_pagina=500)["resultados"]) == 50
    assert len(repo.chat_buscar(user, "plantao", por_pagina=0)["resultados"]) == 1
    p1 = repo.chat_buscar(user, "plantao", por_pagina=50)
    p2 = repo.chat_buscar(user, "plantao", por_pagina=50, antes_de=p1["proximo"])
    assert _ids(p1)[0] == 120 and _ids(p2)[0] == 70  # id decrescente, cursor continua de onde parou

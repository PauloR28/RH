"""Chat interno, Etapa 1 (V072, 13/nov/2026): migration gerada do mesmo DDL do bootstrap, permissões e função por Unidade,
quem vê canal, quem envia, paginação, não lidas e o /chat/ws recusando conexão sem sessão."""

from __future__ import annotations

import asyncio
import os
from datetime import datetime
from pathlib import Path

os.environ.setdefault("RH_SESSION_SECRET_KEY", "teste")

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from rh_api import acesso_catalogo, modulos_catalogo
from rh_api.auth import AuthenticatedUser
from rh_api.rbac import PERMISSION_DEFINITIONS, ROLE_CANDIDATE, ROLE_PERMISSIONS
from rh_api.repositories.chat import ChatRepositoryMixin
from rh_api.repositories.chat_schema import render_migration_sql, render_rollback_sql, schema_statements
from rh_api.services import chat_regras as r
from rh_api.services.chat_hub import ChatHub, Conexao

MIGRATIONS = Path(__file__).resolve().parents[3] / "infra" / "sql" / "migrations"


def _user(perfil="supervisor", *, uid=10, login="ana", perms=("chat.usar",), nome="Ana", sobrenome="Lima", cargo="Supervisora"):
    return AuthenticatedUser(username=login, id_usuario=uid, nome=nome, sobrenome=sobrenome, cargo=cargo, perfil=perfil,
                             permissions=frozenset(perms))


# ------------------------------------------------------------------ migration
def test_migration_v072_e_gerada_do_mesmo_ddl_do_bootstrap():
    assert (MIGRATIONS / "V072__chat_interno.sql").read_text(encoding="utf-8") == render_migration_sql()
    assert (MIGRATIONS / "V072__chat_interno.rollback.sql").read_text(encoding="utf-8") == render_rollback_sql()


def test_migration_v072_e_aditiva_idempotente_ascii_e_utc():
    sql = render_migration_sql()
    assert all(ord(c) < 128 for c in sql)
    assert "DROP " not in sql.upper() and "DELETE " not in sql.upper() and "TRUNCATE" not in sql.upper()
    assert all(s.lstrip().startswith("IF ") for s in schema_statements())
    for tabela in ("chat_canais", "chat_mensagens", "chat_leitura"):
        assert f"CREATE TABLE dbo.{tabela}" in sql
    assert "SYSUTCDATETIME()" in sql and "SYSDATETIME()" not in sql.replace("SYSUTCDATETIME()", "")
    assert "texto NVARCHAR(4000) NOT NULL" in sql
    assert "CREATE INDEX IX_chat_mensagens_canal_id ON dbo.chat_mensagens(id_canal, id_mensagem)" in sql
    # Semente: um "Geral" (conversa, todos enviam) para cada Unidade ativa que ainda não tem.
    assert "N'Geral', 'conversa', NULL, 1" in sql and "o.ativo = 1" in sql


def test_rollback_recusa_quando_ha_mensagens_e_limpa_permissoes_e_funcao():
    rb = render_rollback_sql()
    assert "THROW 50000" in rb
    assert "LIKE 'chat.%'" in rb and "funcao = 'chat'" in rb


# ------------------------------------------------------------------ permissões e função
def test_permissoes_iniciais_do_chat():
    assert {"chat.usar", "chat.administrar"} <= set(PERMISSION_DEFINITIONS)
    assert PERMISSION_DEFINITIONS["chat.administrar"].critical
    for perfil, chaves in ROLE_PERMISSIONS.items():
        # Chat é do core (decisão do Paulo, 13/11): todo perfil interno recebe chat.usar, TI incluída; Candidato fica de fora.
        assert ("chat.usar" in chaves) is (perfil != ROLE_CANDIDATE), perfil
    assert [p for p, chaves in ROLE_PERMISSIONS.items() if "chat.administrar" in chaves] == ["administrador"]


def test_chat_e_do_core_em_todos_os_modulos_e_comeca_desligado_na_unidade():
    assert modulos_catalogo.modulo_dono_padrao("chat.usar", "Chat") == modulos_catalogo.MODULO_CORE
    assert modulos_catalogo.modulo_dono_padrao("chat.administrar", "Chat") == modulos_catalogo.MODULO_CORE
    for modulo in (modulos_catalogo.MODULO_RH, modulos_catalogo.MODULO_OPERACAO, modulos_catalogo.MODULO_TECNOLOGIA):
        assert "chat" in modulos_catalogo.FUNCOES_POR_MODULO[modulo] and modulos_catalogo.funcao_padrao_ativa(modulo, "chat")
    assert "chat" in modulos_catalogo.FUNCOES_POR_OPERACAO
    assert not modulos_catalogo.funcao_ligada_por_padrao_na_unidade("chat")
    assert modulos_catalogo.funcao_ligada_por_padrao_na_unidade("diario")  # as demais continuam "sem linha = ligada"
    assert modulos_catalogo.funcao_da_permissao("chat.usar") == "chat"
    funcao = acesso_catalogo.funcao_de("chat.administrar")
    assert funcao.id == "chat" and funcao.motor == "chat" and not funcao.futura


# ------------------------------------------------------------------ regras puras
def test_quem_ve_canal_global_vinculado_e_sem_vinculo():
    ativas = ["CRF", "BRAVA", "TI"]
    assert r.unidades_visiveis("administrador", [], ativas) == ativas
    assert r.unidades_visiveis("gestor", [], ativas) == ativas
    assert r.unidades_visiveis("supervisor", ["CRF", "INATIVA"], ativas) == ["CRF"]
    assert r.unidades_visiveis("operador", [], ativas) == []  # sem vínculo = nenhum canal (não "vê tudo")
    assert r.unidades_visiveis("control_desk", ["BRAVA"], ativas) == ["BRAVA"]


def test_quem_envia():
    geral = {"tipo": "conversa", "quem_envia": None, "ativo": True}
    comunicados = {"tipo": "comunicados", "quem_envia": '["gestor", "supervisor"]', "ativo": True}
    assert r.pode_enviar("operador", geral)
    assert r.pode_enviar("supervisor", comunicados) and not r.pode_enviar("operador", comunicados)
    assert not r.pode_enviar("gestor", {**comunicados, "quem_envia": None})  # comunicados sem lista: ninguém escreve
    assert not r.pode_enviar("gestor", {**comunicados, "quem_envia": "{quebrado"})  # JSON inválido falha fechado
    assert not r.pode_enviar("operador", {**geral, "ativo": False})


def test_texto_vazio_ou_acima_de_4000_e_recusado():
    assert r.normalizar_texto("  oi\r\ntudo bem?  ") == "oi\ntudo bem?"
    assert len(r.normalizar_texto("a" * 4000)) == 4000
    for ruim in ("", "   \n ", "a" * 4001):
        with pytest.raises(r.TextoInvalido):
            r.normalizar_texto(ruim)


def test_pagina_e_no_maximo_50():
    assert r.limite_pagina(None) == 50 and r.limite_pagina("x") == 50
    assert r.limite_pagina(500) == 50 and r.limite_pagina(0) == 1 and r.limite_pagina(20) == 20


def test_iniciais_e_citacao():
    assert r.iniciais("Lucas Ferreira da Silva") == "LS" and r.iniciais("rh") == "RH" and r.iniciais("") == "?"
    assert r.citacao("linha 1\nlinha 2") == "linha 1 linha 2"
    assert len(r.citacao("x" * 500)) == r.TAMANHO_CITACAO


# ------------------------------------------------------------------ repositório (banco falso)
class _Cursor:
    """Cursor falso: responde pelas primeiras palavras do SQL. Guarda o que foi executado."""

    def __init__(self, db):
        self.db, self.executados, self._linhas, self.description = db, [], [], None
        self.connection = self

    def commit(self):
        self.db["commits"] += 1

    def execute(self, sql, params=()):
        self.executados.append((sql, params))
        texto = " ".join(sql.split())
        self.description = None
        if texto.startswith("SELECT OBJECT_ID('dbo.chat_canais'"):
            self._linhas = [(1, 2, 3)]
        elif texto.startswith("SELECT chave, nome FROM dbo.operacoes"):
            self._linhas = [(k, n) for k, n in self.db["unidades"]]
        elif texto.startswith("SELECT operacao FROM dbo.usuarios_operacoes"):
            self._linhas = [(u,) for u in self.db["vinculos"].get(params[0], [])]
        elif texto.startswith("INSERT INTO dbo.chat_canais"):
            self._linhas = []
        elif texto.startswith("SELECT id_canal, unidade, nome, tipo, quem_envia, ativo FROM dbo.chat_canais"):
            self.description = [("id_canal",), ("unidade",), ("nome",), ("tipo",), ("quem_envia",), ("ativo",)]
            self._linhas = [c for c in self.db["canais"] if c[1] in params]
        elif texto.startswith("SELECT TOP ("):
            self.description = [(c,) for c in _COLUNAS_MSG]
            limite = int(texto.split("TOP (")[1].split(")")[0])
            msgs = [m for m in self.db["mensagens"] if m[1] == params[0] and (len(params) < 2 or m[0] < params[1])]
            self._linhas = sorted(msgs, key=lambda m: -m[0])[:limite]
        elif texto.startswith("SELECT 1 FROM dbo.chat_mensagens WHERE id_mensagem"):
            self._linhas = [(1,)] if any(m[0] == params[0] and m[1] == params[1] for m in self.db["mensagens"]) else []
        elif texto.startswith("INSERT INTO dbo.chat_mensagens"):
            novo = max([m[0] for m in self.db["mensagens"]] + [0]) + 1
            self.db["mensagens"].append((novo, params[0], params[2], params[3], params[4], params[5], params[6],
                                         datetime(2026, 11, 13, 13, 0), None, None, None, None, None))
            self._linhas = [(novo,)]
        elif texto.startswith("SELECT m.id_mensagem"):
            self.description = [(c,) for c in _COLUNAS_MSG]
            self._linhas = [m for m in self.db["mensagens"] if m[0] == params[0]]
        elif texto.startswith("UPDATE dbo.chat_leitura"):
            self.db["leitura"][(params[1], params[2])] = max(self.db["leitura"].get((params[1], params[2]), 0), params[0])
            self._linhas = []
        elif texto.startswith("SELECT MAX(id_mensagem)"):
            ids = [m[0] for m in self.db["mensagens"] if m[1] == params[0]]
            self._linhas = [(max(ids) if ids else None,)]
        elif texto.startswith("SELECT m.id_canal, COUNT(*)"):
            usuario, *ids, eu = params
            conta = {}
            for m in self.db["mensagens"]:
                if m[1] in ids and m[2] != eu and m[0] > self.db["leitura"].get((usuario, m[1]), 0) and m[9] is None:
                    conta[m[1]] = conta.get(m[1], 0) + 1
            self._linhas = list(conta.items())
        elif texto.startswith("SELECT uo.operacao, COUNT"):
            self._linhas = [("CRF", 12)]
        else:
            raise AssertionError(f"SQL inesperado no teste: {texto[:90]}")

    def fetchall(self):
        return list(self._linhas)

    def fetchone(self):
        return self._linhas[0] if self._linhas else None

    def close(self):
        pass

    def rollback(self):
        pass

    def cursor(self):
        return self


_COLUNAS_MSG = ("id_mensagem", "id_canal", "autor_login", "autor_nome", "autor_cargo", "texto", "responde_a", "criado_em",
                "editado_em", "apagado_em", "cita_autor", "cita_texto", "cita_apagada")


class _Repo(ChatRepositoryMixin):
    _chat_v072_ok = True

    def __init__(self, db):
        self.db = db
        self.cursor_atual = None

    def _connect(self):
        self.cursor_atual = _Cursor(self.db)
        return self.cursor_atual


def _msg(i, canal=1, autor="bia", apagada=None):
    return (i, canal, autor, "Bia Souza", "Operadora", f"msg {i}", None, datetime(2026, 11, 13, 12, 0), None, apagada, None, None, None)


@pytest.fixture
def db(monkeypatch):
    import rh_api.repositories.chat as chat_repo

    monkeypatch.setattr(chat_repo, "_semeado_em", 0.0)
    desligadas: set[str] = set()
    monkeypatch.setattr(ChatRepositoryMixin, "_chat_funcao_ligada", staticmethod(lambda u: u not in desligadas))
    return {
        "unidades": [("BRAVA", "Brava"), ("CRF", "CRF / Flamengo"), ("TI", "Tecnologia")],
        "vinculos": {10: ["CRF"], 11: []},
        "canais": [(1, "CRF", "Geral", "conversa", None, True), (2, "BRAVA", "Geral", "conversa", None, True),
                   (3, "CRF", "Avisos", "comunicados", '["gestor"]', True), (4, "TI", "Geral", "conversa", None, True)],
        "mensagens": [],
        "leitura": {},
        "commits": 0,
        "desligadas": desligadas,
    }


def test_supervisor_ve_so_canais_da_sua_unidade_e_gestor_ve_todos(db):
    repo = _Repo(db)
    meus = repo.chat_listar_canais(_user("supervisor", uid=10))
    assert [(c["unidade"], c["nome"]) for c in meus["canais"]] == [("CRF", "Geral"), ("CRF", "Avisos")]
    assert meus["eu"] == {"login": "ana", "nome": "Ana Lima", "cargo": "Supervisora", "iniciais": "AL"}
    todos = repo.chat_listar_canais(_user("gestor", uid=99))
    assert {c["id"] for c in todos["canais"]} == {1, 2, 3, 4}


def test_sem_vinculo_nao_ve_canal_nenhum(db):
    assert _Repo(db).chat_listar_canais(_user("operador", uid=11))["canais"] == []


def test_canal_fora_do_escopo_responde_404_e_sem_permissao_403(db):
    repo = _Repo(db)
    with pytest.raises(HTTPException) as fora:
        repo.chat_mensagens(_user("supervisor", uid=10), 2)
    assert fora.value.status_code == 404
    with pytest.raises(HTTPException) as sem:
        repo.chat_mensagens(_user("supervisor", uid=10, perms=()), 1)
    assert sem.value.status_code == 403


def test_funcao_chat_desligada_na_unidade_vence_a_permissao(db):
    db["desligadas"].add("CRF")
    repo = _Repo(db)
    assert repo.chat_listar_canais(_user("supervisor", uid=10))["canais"] == []
    assert {c["id"] for c in repo.chat_listar_canais(_user("administrador", uid=1, perms=("chat.usar", "chat.administrar")))["canais"]} == {2, 4}
    with pytest.raises(HTTPException) as exc:
        repo.chat_enviar(_user("supervisor", uid=10), 1, "oi")
    assert exc.value.status_code == 404


def test_quem_envia_e_conferido_no_servidor(db):
    repo = _Repo(db)
    with pytest.raises(HTTPException) as exc:
        repo.chat_enviar(_user("supervisor", uid=10), 3, "aviso")
    assert exc.value.status_code == 403
    canais = {c["id"]: c for c in repo.chat_listar_canais(_user("supervisor", uid=10))["canais"]}
    assert canais[1]["pode_enviar"] and not canais[3]["pode_enviar"] and not canais[3]["todos_enviam"]


def test_enviar_grava_autor_marca_lido_e_recusa_resposta_de_outro_canal(db):
    db["mensagens"] = [_msg(1, canal=2)]
    repo = _Repo(db)
    with pytest.raises(HTTPException) as exc:
        repo.chat_enviar(_user("supervisor", uid=10), 1, "oi", responde_a=1)
    assert exc.value.status_code == 422
    with pytest.raises(HTTPException) as vazio:
        repo.chat_enviar(_user("supervisor", uid=10), 1, "   ")
    assert vazio.value.status_code == 422
    nova = repo.chat_enviar(_user("supervisor", uid=10), 1, "  Bom dia, equipe!  ")
    assert nova["texto"] == "Bom dia, equipe!" and nova["autor_nome"] == "Ana Lima" and nova["autor_cargo"] == "Supervisora"
    assert nova["criado_em"] == "2026-11-13T13:00:00Z"  # UTC com Z: a tela converte para a hora local
    assert db["leitura"][("ana", 1)] == nova["id"]


def test_paginacao_ultimas_50_e_antes_de(db):
    db["mensagens"] = [_msg(i) for i in range(1, 121)]
    repo = _Repo(db)
    pagina = repo.chat_mensagens(_user("supervisor", uid=10), 1)
    ids = [m["id"] for m in pagina["mensagens"]]
    assert ids == list(range(71, 121)) and pagina["tem_mais"]
    antes = repo.chat_mensagens(_user("supervisor", uid=10), 1, antes_de=71)
    assert [m["id"] for m in antes["mensagens"]] == list(range(21, 71)) and antes["tem_mais"]
    fim = repo.chat_mensagens(_user("supervisor", uid=10), 1, antes_de=21)
    assert [m["id"] for m in fim["mensagens"]] == list(range(1, 21)) and not fim["tem_mais"]


def test_nao_lidas_contam_dos_outros_depois_da_ultima_lida(db):
    db["mensagens"] = [_msg(1), _msg(2), _msg(3, autor="ana"), _msg(4), _msg(5, apagada=datetime(2026, 11, 13))]
    repo = _Repo(db)
    eu = _user("supervisor", uid=10)
    assert {c["id"]: c["nao_lidas"] for c in repo.chat_listar_canais(eu)["canais"]}[1] == 3  # 1, 2 e 4 (a minha e a apagada não)
    assert repo.chat_marcar_lido(eu, 1, ate_id=2)["ultima_mensagem_lida"] == 2
    assert {c["id"]: c["nao_lidas"] for c in repo.chat_listar_canais(eu)["canais"]}[1] == 1
    assert repo.chat_marcar_lido(eu, 1)["ultima_mensagem_lida"] == 5
    assert repo.chat_marcar_lido(eu, 1, ate_id=999)["ultima_mensagem_lida"] == 5  # nunca passa da última do canal
    assert {c["id"]: c["nao_lidas"] for c in repo.chat_listar_canais(eu)["canais"]}[1] == 0


# ------------------------------------------------------------------ função Chat por Unidade (motor de acesso de verdade)
@pytest.fixture
def motor_real(db, monkeypatch):
    """Usa a camada função real (services/acesso): só a Unidade com linha ativo=1 em operacoes_modulos tem o Chat."""
    from rh_api.services import acesso, acesso_cache

    monkeypatch.setattr(ChatRepositoryMixin, "_chat_funcao_ligada", staticmethod(_funcao_real))
    acesso_cache.definir_carregador(lambda: acesso_cache.FotoAcessos(ok=True, unidades={
        "CRF": acesso_cache.Unidade("CRF", "CRF / Flamengo", "operacao", "operacao", True),
        "BRAVA": acesso_cache.Unidade("BRAVA", "Brava", "operacao", "operacao", True),
        "TI": acesso_cache.Unidade("TI", "Tecnologia", "setor", "tecnologia", True),
    }))

    def ligar(*unidades):
        acesso.definir_carregador(lambda: acesso.EstadoModulos(ligadas_operacao={u: frozenset({"chat"}) for u in unidades}, de_banco=True))

    ligar()
    yield ligar
    acesso.definir_carregador(None)
    acesso_cache.definir_carregador(None)


def _funcao_real(unidade):
    from rh_api.services import acesso, acesso_cache

    return acesso.funcao_ligada_na_unidade("chat", unidade, acesso_cache.modulo_da_unidade(unidade))


def test_chat_comeca_desligado_em_todas_as_unidades(db, motor_real):
    repo = _Repo(db)
    assert repo.chat_listar_canais(_user("administrador", uid=1, perms=("chat.usar", "chat.administrar")))["canais"] == []
    assert repo.chat_ids_canais(_user("supervisor", uid=10)) == []


def test_ti_com_chat_usar_e_unidade_ligada_ve_o_chat(db, motor_real):
    db["vinculos"][20] = ["TI"]
    tecnico = _user("tecnico_pleno", uid=20, login="caio", cargo="Técnico de TI")
    motor_real("TI")
    assert [(c["unidade"], c["nome"]) for c in _Repo(db).chat_listar_canais(tecnico)["canais"]] == [("TI", "Geral")]
    assert _Repo(db).chat_enviar(tecnico, 4, "Servidor de arquivos volta às 13h.")["autor_cargo"] == "Técnico de TI"


def test_unidade_desligada_nao_ve_mesmo_com_permissao(db, motor_real):
    motor_real("BRAVA")  # só a Brava ligou; a CRF (unidade da Ana) não
    repo = _Repo(db)
    ana = _user("supervisor", uid=10)
    assert repo.chat_listar_canais(ana)["canais"] == []
    for acao in (lambda: repo.chat_mensagens(ana, 1), lambda: repo.chat_enviar(ana, 1, "oi"), lambda: repo.chat_marcar_lido(ana, 1)):
        with pytest.raises(HTTPException) as exc:
            acao()
        assert exc.value.status_code == 404
    gestor = _user("gestor", uid=99)
    assert {c["id"] for c in repo.chat_listar_canais(gestor)["canais"]} == {2}  # global vê só onde está ligado


def test_desligar_a_unidade_depois_de_ligada_vale_na_hora(db, motor_real):
    from rh_api.services import acesso

    motor_real("CRF")
    assert _Repo(db).chat_ids_canais(_user("supervisor", uid=10)) == [1, 3]
    acesso.definir_carregador(lambda: acesso.EstadoModulos(desligadas_operacao={"CRF": frozenset({"chat"})}, de_banco=True))
    assert _Repo(db).chat_ids_canais(_user("supervisor", uid=10)) == []


def test_mensagem_apagada_nao_devolve_o_texto():
    saida = ChatRepositoryMixin._chat_saida(dict(zip(_COLUNAS_MSG, _msg(7, apagada=datetime(2026, 11, 13)))))
    assert saida["apagada"] and saida["texto"] == ""


# ------------------------------------------------------------------ hub
class _Socket:
    def __init__(self, falha=False):
        self.recebidos, self.falha = [], falha

    async def send_json(self, dado):
        if self.falha:
            raise RuntimeError("caiu")
        self.recebidos.append(dado)


def test_hub_avisa_so_quem_pode_ver_o_canal_e_descarta_conexao_caida():
    hub = ChatHub()
    a, b, c = _Socket(), _Socket(), _Socket(falha=True)

    async def roteiro():
        await hub.entrar(Conexao(a, "ana", frozenset({1})))
        await hub.entrar(Conexao(b, "bia", frozenset({2})))
        await hub.entrar(Conexao(c, "caio", frozenset({1})))
        return await hub.publicar(1, {"tipo": "mensagem", "id_canal": 1})

    assert asyncio.run(roteiro()) == 1
    assert a.recebidos == [{"tipo": "mensagem", "id_canal": 1}] and b.recebidos == []
    assert hub.total() == 2


# ------------------------------------------------------------------ /chat/ws
@pytest.fixture
def cliente(monkeypatch):
    from rh_api.main import app
    from rh_api.routers import chat as rota

    def falso(token):
        if token == "valido":
            return _user("supervisor", uid=10)
        if token == "candidato":
            return _user("candidato", uid=12, perms=())
        if token == "desligado":
            return _user("operador", uid=13, login="dani")
        raise HTTPException(status_code=401, detail="Token inválido.")

    monkeypatch.setattr(rota, "usuario_do_token", falso)
    canais_por_login = {"ana": [1, 3], "dani": []}  # dani: Chat desligado nas Unidades dela
    monkeypatch.setattr(rota, "get_repository", lambda: type("R", (), {"chat_ids_canais": staticmethod(lambda u: canais_por_login.get(u.username, []))})())
    return TestClient(app)


def _codigo_de_fechamento(cliente, primeira):
    with cliente.websocket_connect("/chat/ws") as ws:
        if primeira is not None:
            ws.send_json(primeira)
        with pytest.raises(WebSocketDisconnect) as exc:
            ws.receive_json()
    return exc.value.code


def test_ws_recusa_sem_sessao(cliente):
    assert _codigo_de_fechamento(cliente, {"tipo": "auth", "token": "invalido"}) == 4401
    assert _codigo_de_fechamento(cliente, {"tipo": "auth"}) == 4401
    assert _codigo_de_fechamento(cliente, {"tipo": "ping"}) == 4401


def test_ws_recusa_quem_nao_tem_chat_usar_ou_tem_o_chat_desligado(cliente):
    assert _codigo_de_fechamento(cliente, {"tipo": "auth", "token": "candidato"}) == 4403
    assert _codigo_de_fechamento(cliente, {"tipo": "auth", "token": "desligado"}) == 4403


def test_ws_com_sessao_recebe_os_canais_e_responde_ping(cliente):
    with cliente.websocket_connect("/chat/ws") as ws:
        ws.send_json({"tipo": "auth", "token": "valido"})
        assert ws.receive_json() == {"tipo": "pronto", "canais": [1, 3]}
        ws.send_json({"tipo": "ping"})
        assert ws.receive_json() == {"tipo": "pong"}


def test_usuario_do_token_recusa_token_falso():
    from rh_api.dependencies import usuario_do_token

    with pytest.raises(HTTPException) as exc:
        usuario_do_token("nao-e-um-token")
    assert exc.value.status_code == 401

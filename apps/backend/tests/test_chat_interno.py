"""Chat interno, Etapa 1 (V072, 13/nov/2026): migration gerada do mesmo DDL do bootstrap, permissões e função por Unidade,
quem vê canal, quem envia, paginação, não lidas e o /chat/ws recusando conexão sem sessão."""

from __future__ import annotations

import asyncio
import os
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("RH_SESSION_SECRET_KEY", "teste")

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from rh_api import acesso_catalogo, modulos_catalogo
from rh_api.auth import AuthenticatedUser
from rh_api.rbac import PERMISSION_DEFINITIONS, ROLE_CANDIDATE, ROLE_PERMISSIONS
from rh_api.repositories.chat import ChatRepositoryMixin
from rh_api.repositories.chat_busca import ChatBuscaRepositoryMixin
from rh_api.repositories.chat_curtidas import ChatCurtidasRepositoryMixin
from rh_api.repositories.chat_diretas import ChatDiretasRepositoryMixin
from rh_api.repositories.chat_schema import render_migration_sql, render_rollback_sql, schema_statements
from rh_api.services import chat_regras as r
from rh_api.services.chat_hub import ChatHub, Conexao

MIGRATIONS = Path(__file__).resolve().parents[3] / "infra" / "sql" / "migrations"


def _user(perfil="supervisor", *, uid=10, login="ana", perms=("chat.usar",), nome="Ana", sobrenome="Lima", cargo="Supervisora"):
    return AuthenticatedUser(username=login, id_usuario=uid, nome=nome, sobrenome=sobrenome, cargo=cargo, perfil=perfil,
                             permissions=frozenset(perms))


# ------------------------------------------------------------------ migration
def test_migration_v072_e_gerada_do_mesmo_ddl_do_bootstrap():
    assert (MIGRATIONS / "V082__chat_interno.sql").read_text(encoding="utf-8") == render_migration_sql()
    assert (MIGRATIONS / "V082__chat_interno.rollback.sql").read_text(encoding="utf-8") == render_rollback_sql()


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
_COLUNAS_CANAL = ("id_canal", "unidade", "nome", "tipo", "quem_envia", "quem_ve", "permite_anexos", "padrao", "ativo", "arquivado_em", "criado_por_id", "fechado_em")
AGORA = datetime(2026, 11, 13, 13, 0)


def _canal(id_canal, unidade, nome, tipo="conversa", quem_envia=None, quem_ve=None, padrao=False, anexos=True, ativo=True, arquivado=None, dono=None):
    return {"id_canal": id_canal, "unidade": unidade, "nome": nome, "tipo": tipo, "quem_envia": quem_envia, "quem_ve": quem_ve,
            "permite_anexos": anexos, "padrao": padrao, "ativo": ativo, "arquivado_em": arquivado,
            "criado_por_id": dono, "fechado_em": None}


class _Cursor:
    """Cursor falso: responde pelas primeiras palavras do SQL. Guarda o que foi executado."""

    def __init__(self, db):
        self.db, self.executados, self._linhas, self.description, self.rowcount = db, [], [], None, -1
        self.connection = self

    def commit(self):
        self.db["commits"] += 1

    def _canais(self, filtro):
        self.description = [(c,) for c in _COLUNAS_CANAL]
        self._linhas = [tuple(c[k] for k in _COLUNAS_CANAL) for c in self.db["canais"] if filtro(c)]

    def execute(self, sql, params=()):
        self.executados.append((sql, params))
        texto = " ".join(sql.split())
        self.description = None
        self._linhas = []
        db = self.db
        if texto.startswith("SELECT OBJECT_ID('dbo.chat_canais'"):
            self._linhas = [(1, 2, 3, 4, 1, 5, 6, 7, 8, 4, 9, 10, 11, 12)]
        elif texto.startswith("SELECT chave, nome FROM dbo.operacoes"):
            self._linhas = [(k, n) for k, n in db["unidades"]]
        elif texto.startswith("SELECT operacao FROM dbo.usuarios_operacoes"):
            self._linhas = [(u,) for u in db["vinculos"].get(params[0], [])]
        elif texto.startswith("SELECT id_perfil, nome FROM dbo.perfis"):
            self._linhas = list(db["perfis"].items())
        elif texto.startswith("INSERT INTO dbo.chat_canais (unidade, nome, tipo, quem_envia, ativo, criado_por) SELECT"):
            pass  # semente do Geral: os canais do teste já existem
        elif texto.startswith("INSERT INTO dbo.chat_canais (unidade, nome, tipo, quem_envia, ativo, criado_por) OUTPUT"):
            novo = max(c["id_canal"] for c in db["canais"]) + 1
            db["canais"].append(_canal(novo, params[0], params[1], "direta"))
            self._linhas = [(novo,)]
        elif texto.startswith("INSERT INTO dbo.chat_canal_membros"):
            db["membros"].append(params)
        elif texto.startswith("SELECT o.chave, o.nome FROM dbo.usuarios_operacoes uo JOIN dbo.operacoes o"):
            nomes = dict(db["unidades"])
            self._linhas = [(u, nomes[u]) for u in db["vinculos"].get(params[0], []) if u in nomes]
        elif texto.startswith("SELECT unidade, icone FROM dbo.chat_unidade_config"):
            self._linhas = [(u, i) for u, i in db.get("icones", {}).items() if u in params]
        elif texto.startswith("UPDATE dbo.chat_unidade_config SET icone"):
            db.setdefault("icones", {})[params[2]] = params[0]
        elif texto.startswith("SELECT unidade, regra_dm FROM dbo.chat_unidade_config"):
            self._linhas = [(u, g) for u, g in db["regras"].items() if u in params]
        elif texto.startswith("SELECT u.id_usuario, u.login, u.nome, u.sobrenome, u.cargo, u.perfil_id FROM dbo.usuarios_operacoes"):
            self._linhas = [(i, *db["usuarios"][i]) for i, us in db["vinculos"].items() if params[0] in us and i in db["usuarios"]]
        elif texto.startswith("SELECT id_operador, id_supervisor FROM dbo.usuarios_supervisores"):
            self._linhas = [(o, sp) for o, sp in db["supervisores"] if o in params or sp in params]
        elif texto.startswith("SELECT id_canal FROM dbo.chat_canais WHERE unidade = ? AND nome = ? AND tipo = 'direta'"):
            self._linhas = [(c["id_canal"],) for c in db["canais"] if c["unidade"] == params[0] and c["nome"] == params[1] and c["tipo"] == "direta"]
        elif texto.startswith("SELECT c.id_canal, c.unidade, c.nome, o.id_usuario FROM dbo.chat_canal_membros eu"):
            meus = {c for c, u, _l in db["membros"] if u == params[0]}
            canais = {c["id_canal"]: c for c in db["canais"] if c["tipo"] == "direta" and c["ativo"]}
            self._linhas = [(c, canais[c]["unidade"], canais[c]["nome"], u) for c, u, _l in db["membros"] if c in meus and c in canais and u != params[0]]
        elif texto.startswith("SELECT unidade, dm_pessoas, dm_perfis FROM dbo.chat_unidade_config"):
            h = db.setdefault("habilitados", {}).get(params[0])
            self._linhas = [(params[0], h[0], h[1])] if h else []
        elif texto.startswith("UPDATE dbo.chat_unidade_config SET regra_dm"):
            db["regras"][params[4]] = params[0]
            db.setdefault("habilitados", {})[params[4]] = (params[1], params[2])
        elif texto.startswith("UPDATE dbo.chat_canais SET padrao = 1"):
            pass
        elif texto.startswith("INSERT INTO dbo.chat_canais (unidade, nome, tipo, quem_envia, quem_ve, permite_anexos"):
            novo = max(c["id_canal"] for c in db["canais"]) + 1
            unidade, nome, tipo, qe, qv, anexos, _por, dono = params
            db["canais"].append(_canal(novo, unidade, nome, tipo, qe, qv, anexos=bool(anexos), dono=dono))
            self._linhas = [(novo,)]
        elif texto.startswith("SELECT id_canal, unidade, nome") and "WHERE ativo = 1 AND arquivado_em IS NULL AND tipo <> 'direta' AND unidade IN" in texto:
            self._canais(lambda c: c["ativo"] and c["arquivado_em"] is None and c["tipo"] != "direta" and c["unidade"] in params)
        elif texto.startswith("SELECT id_canal, unidade, nome") and "WHERE id_canal = ? AND tipo <> 'direta'" in texto:
            self._canais(lambda c: c["id_canal"] == params[0] and c["tipo"] != "direta")
        elif texto.startswith("SELECT id_canal, unidade, nome") and "WHERE unidade = ? AND tipo <> 'direta'" in texto:
            self._canais(lambda c: c["unidade"] == params[0] and c["tipo"] != "direta")
        elif texto.startswith("SELECT id_canal FROM dbo.chat_canais WHERE unidade = ? AND nome = ?"):
            self._linhas = [(c["id_canal"],) for c in db["canais"] if c["unidade"] == params[0] and c["nome"] == params[1] and c["id_canal"] != params[2]]
        elif texto.startswith("UPDATE dbo.chat_canais SET nome = ?"):
            nome, tipo, qe, qv, anexos, _por, id_canal = params
            next(c for c in db["canais"] if c["id_canal"] == id_canal).update(nome=nome, tipo=tipo, quem_envia=qe, quem_ve=qv, permite_anexos=bool(anexos))
        elif texto.startswith("UPDATE dbo.chat_canais SET ativo = 0"):
            next(c for c in db["canais"] if c["id_canal"] == params[2]).update(ativo=False, arquivado_em=AGORA)
        elif texto.startswith("UPDATE dbo.chat_canais SET ativo = 1"):
            next(c for c in db["canais"] if c["id_canal"] == params[1]).update(ativo=True, arquivado_em=None)
        elif texto.startswith("SELECT TOP (") and "AS anexo_nome FROM dbo.chat_mensagens m" in texto:  # busca
            from rh_api.repositories.chat_busca import _sem_acento

            def normal(t):
                return "".join(_sem_acento(c) for c in str(t or ""))

            limite = int(texto.split("TOP (")[1].split(")")[0])
            *resto, padrao, _padrao2 = params
            com_cursor = "m.id_mensagem < ?" in texto
            if com_cursor:
                *ids, desde, antes = resto
            else:
                (*ids, desde), antes = resto, None
            termo = normal(padrao[1:-1].replace("\\%", "%").replace("\\_", "_").replace("\\[", "["))
            anexos = {a["id_mensagem"]: a for a in db["anexos"].values() if a["situacao"] != "bloqueado"}
            achadas = []
            for m in sorted(db["mensagens"], key=lambda m: -m[0]):
                if m[1] not in ids or m[9] is not None or m[7] < desde or (antes and m[0] >= antes):
                    continue
                nome_anexo = anexos.get(m[0], {}).get("nome")
                if termo in normal(m[5]) or (nome_anexo and termo in normal(nome_anexo)):
                    achadas.append((m[0], m[1], m[3], m[4], m[5], m[7], nome_anexo))
            self.description = [(c,) for c in ("id_mensagem", "id_canal", "autor_nome", "autor_cargo", "texto", "criado_em", "anexo_nome")]
            self._linhas = achadas[:limite]
        elif texto.startswith("SELECT TOP (") and "m.id_mensagem <= ?" in texto:  # em volta de: até a mensagem
            self.description = [(c,) for c in _COLUNAS_MSG]
            limite = int(texto.split("TOP (")[1].split(")")[0])
            msgs = [m for m in db["mensagens"] if m[1] == params[0] and m[0] <= params[1]]
            self._linhas = [self._com_anexo(m) for m in sorted(msgs, key=lambda m: -m[0])[:limite]]
        elif texto.startswith("SELECT TOP (") and "m.id_mensagem > ?" in texto:  # em volta de: depois da mensagem
            self.description = [(c,) for c in _COLUNAS_MSG]
            limite = int(texto.split("TOP (")[1].split(")")[0])
            msgs = [m for m in db["mensagens"] if m[1] == params[0] and m[0] > params[1]]
            self._linhas = [self._com_anexo(m) for m in sorted(msgs, key=lambda m: m[0])[:limite]]
        elif texto.startswith("SELECT TOP ("):
            self.description = [(c,) for c in _COLUNAS_MSG]
            limite = int(texto.split("TOP (")[1].split(")")[0])
            msgs = [m for m in db["mensagens"] if m[1] == params[0] and (len(params) < 2 or m[0] < params[1])]
            self._linhas = [self._com_anexo(m) for m in sorted(msgs, key=lambda m: -m[0])[:limite]]
        elif texto.startswith("SELECT 1 FROM dbo.chat_mensagens WHERE id_mensagem"):
            self._linhas = [(1,)] if any(m[0] == params[0] and m[1] == params[1] for m in db["mensagens"]) else []
        elif texto.startswith("INSERT INTO dbo.chat_mensagens_historico"):
            db["historico"].append(params)
        elif texto.startswith("INSERT INTO dbo.chat_mensagens"):
            novo = max([m[0] for m in db["mensagens"]] + [0]) + 1
            db["mensagens"].append((novo, params[0], params[2], params[3], params[4], params[5], params[6], AGORA, None, None, None, None, None,
                                    None, None, None, None, None))
            self._linhas = [(novo,)]
        elif texto.startswith("SELECT id_canal, autor_login, texto, apagado_em, CASE"):
            prazo, id_msg = params
            self._linhas = [(m[1], m[2], m[5], m[9], 1 if (AGORA - m[7]).total_seconds() <= prazo * 60 else 0) for m in db["mensagens"] if m[0] == id_msg]
        elif texto.startswith("UPDATE dbo.chat_mensagens SET texto = ?"):
            novo_texto, id_msg, autor, prazo = params
            self.rowcount = 0
            for i, m in enumerate(db["mensagens"]):
                if m[0] == id_msg and m[2] == autor and m[9] is None and (AGORA - m[7]).total_seconds() <= prazo * 60:
                    db["mensagens"][i] = (*m[:5], novo_texto, m[6], m[7], AGORA, *m[9:])
                    self.rowcount = 1
        elif texto.startswith("SELECT m.id_mensagem"):
            self.description = [(c,) for c in _COLUNAS_MSG]
            self._linhas = [self._com_anexo(m) for m in db["mensagens"] if m[0] == params[0]]
        elif texto.startswith("INSERT INTO dbo.chat_anexos"):
            id_msg, nome, chave, mime, tamanho, sha, situacao = params
            novo = len(db["anexos"]) + 1
            db["anexos"][novo] = {"id_mensagem": id_msg, "nome": nome, "chave": chave, "mime": mime, "tamanho": tamanho, "sha": sha, "situacao": situacao}
        elif texto.startswith("SELECT a.chave, a.situacao, a.nome_original, a.id_mensagem"):
            a = db["anexos"].get(params[0])
            m = a and next(x for x in db["mensagens"] if x[0] == a["id_mensagem"])
            self._linhas = [(a["chave"], a["situacao"], a["nome"], a["id_mensagem"], m[1], m[2])] if a else []
        elif texto.startswith("SELECT a.chave, a.situacao, a.nome_original, a.mime"):
            a = db["anexos"].get(params[0])
            m = a and next(x for x in db["mensagens"] if x[0] == a["id_mensagem"])
            self._linhas = [(a["chave"], a["situacao"], a["nome"], a["mime"], a["tamanho"], m[1], m[9])] if a else []
        elif texto.startswith("UPDATE dbo.chat_anexos SET situacao"):
            situacao, detalhe, id_anexo = params
            if db["anexos"][id_anexo]["situacao"] == "analise":
                db["anexos"][id_anexo].update(situacao=situacao, detalhe=detalhe)
        elif texto.startswith("INSERT INTO notificacoes"):
            db["notificacoes"].append(params)
        elif texto.startswith("UPDATE dbo.chat_leitura"):
            db["leitura"][(params[1], params[2])] = max(db["leitura"].get((params[1], params[2]), 0), params[0])
        elif texto.startswith("SELECT MAX(id_mensagem)"):
            ids = [m[0] for m in db["mensagens"] if m[1] == params[0]]
            self._linhas = [(max(ids) if ids else None,)]
        elif texto.startswith("SELECT m.id_canal, COUNT(*)") and "dbo.chat_curtidas" in texto:  # pendentes (Comunicados)
            *ids, usuario, _eu = params
            conta = {}
            for m in db["mensagens"]:
                if m[1] in ids and m[9] is None and m[2] != usuario and not db["curtidas"].get((m[0], usuario), {}).get("ativo"):
                    conta[m[1]] = conta.get(m[1], 0) + 1
            self._linhas = list(conta.items())
        elif texto.startswith("SELECT id_mensagem, SUM(CASE WHEN ativo = 1"):
            usuario, *ids = params
            agrupado = {}
            for (i, u), c in db["curtidas"].items():
                if i in ids:
                    t, eu = agrupado.get(i, (0, 0))
                    agrupado[i] = (t + (1 if c["ativo"] else 0), max(eu, 1 if (u == usuario and c["ativo"]) else 0))
            self._linhas = [(i, t, eu) for i, (t, eu) in agrupado.items()]
        elif texto.startswith("SELECT id_canal, autor_login, apagado_em FROM dbo.chat_mensagens"):
            self._linhas = [(m[1], m[2], m[9]) for m in db["mensagens"] if m[0] == params[0]]
        elif texto.startswith("UPDATE dbo.chat_curtidas SET ativo = 1"):
            chave = (params[0], params[1])
            atual = db["curtidas"].get(chave)
            if atual:
                atual.update(ativo=True, curtido_em=AGORA)
            else:
                db["curtidas"][chave] = {"ativo": True, "primeira": AGORA, "curtido_em": AGORA}
        elif texto.startswith("UPDATE dbo.chat_curtidas SET ativo = 0"):
            if (params[0], params[1]) in db["curtidas"]:
                db["curtidas"][(params[0], params[1])]["ativo"] = False
        elif texto.startswith("SELECT id_canal, autor_login, autor_nome, texto, criado_em, apagado_em FROM dbo.chat_mensagens"):
            self._linhas = [(m[1], m[2], m[3], m[5], m[7], m[9]) for m in db["mensagens"] if m[0] == params[0]]
        elif texto.startswith("SELECT u.id_usuario, u.login, u.email, u.nome, u.sobrenome, u.cargo, u.perfil_id, u.id_equipe FROM dbo.usuarios_operacoes"):
            self._linhas = [(i, u[0], u[0] + "@c24h", u[1], u[2], u[3], u[4], db.get("equipe_de", {}).get(i)) for i, u in db["usuarios"].items() if params[0] in db["vinculos"].get(i, [])]
        elif texto.startswith("SELECT c.usuario, c.primeira_leitura_em, c.ativo, u.nome, u.sobrenome, u.cargo FROM dbo.chat_curtidas c"):
            por_login = {u[0]: u for u in db["usuarios"].values()}
            self._linhas = [(u, c["primeira"], c["ativo"], *(por_login.get(u, (u, u, "", ""))[1:4])) for (i, u), c in db["curtidas"].items() if i == params[0]]
        elif texto.startswith("SELECT m.id_canal, COUNT(*)"):
            usuario, *ids, eu = params
            conta = {}
            for m in db["mensagens"]:
                if m[1] in ids and m[2] != eu and m[0] > db["leitura"].get((usuario, m[1]), 0) and m[9] is None:
                    conta[m[1]] = conta.get(m[1], 0) + 1
            self._linhas = list(conta.items())
        elif texto.startswith("SELECT uo.operacao, u.perfil_id, COUNT"):
            self._linhas = [(u, p, n) for (u, p), n in db["pessoas"].items() if u in params]
        elif texto.startswith("SELECT login, avatar_ilustrado FROM dbo.usuarios"):
            self._linhas = [(lg, db.get("avatares_login", {}).get(lg, "")) for lg in params]
        elif texto.startswith("SELECT id_usuario, avatar_ilustrado FROM dbo.usuarios"):
            self._linhas = [(i, db.get("avatares", {}).get(i, "")) for i in params]
        elif texto.startswith("SELECT mm.id_mensagem, u.id_usuario"):
            self._linhas = [x for x in db.get("mencoes", []) if x[0] in params]
        elif texto.startswith("SELECT m.id_canal, COUNT(*) FROM dbo.chat_mensagem_mencoes"):
            self._linhas = []
        elif texto.startswith("INSERT INTO dbo.chat_mensagem_mencoes"):
            db.setdefault("gravadas", []).append((params[0], params[1]))
        elif texto.startswith("SELECT id_equipe FROM dbo.usuarios WHERE id_usuario"):
            eq = db.get("equipe_de", {}).get(params[0])
            self._linhas = [(eq,)]
        elif texto.startswith("SELECT id_canal, papel, tipo, ref FROM dbo.chat_canal_acesso"):
            self._linhas = [a for a in db.get("acesso", []) if a[0] in params]
        elif texto.startswith("DELETE FROM dbo.chat_canal_acesso WHERE id_canal = ? AND tipo = 'pessoa'"):
            db["acesso"] = [a for a in db.get("acesso", []) if not (a[0] == params[0] and a[2] == "pessoa" and a[3] == params[1])]
        elif texto.startswith("DELETE FROM dbo.chat_canal_acesso"):
            db["acesso"] = [a for a in db.get("acesso", []) if a[0] != params[0]]
        elif texto.startswith("INSERT INTO dbo.chat_canal_acesso"):
            db.setdefault("acesso", []).append((params[0], params[1], params[2], params[3]))
        elif texto.startswith("SELECT DISTINCT uo.operacao, u.id_usuario"):
            self._linhas = [
                (op, uid, nome, sobrenome, login, perfil, cargo, db.get("equipe_de", {}).get(uid), db.get("equipes", {}).get(db.get("equipe_de", {}).get(uid)))
                for uid, (login, nome, sobrenome, cargo, perfil) in db["usuarios"].items() for op in db["vinculos"].get(uid, []) if op in params
            ]
        elif texto.startswith("SELECT id_equipe, nome FROM dbo.equipes_operacao"):
            self._linhas = [(i, n) for i, n in db.get("equipes", {}).items()]
        elif texto.startswith("SELECT u.perfil_id, COUNT"):
            self._linhas = [(p, n) for (u, p), n in db["pessoas"].items() if u == params[0]]
        else:
            raise AssertionError(f"SQL inesperado no teste: {texto[:90]}")

    def _com_anexo(self, m):
        """Mensagem + colunas do LEFT JOIN com chat_anexos (1 anexo por mensagem)."""
        achado = next(((i, a) for i, a in self.db["anexos"].items() if a["id_mensagem"] == m[0]), None)
        if not achado:
            return tuple(m[:13]) + (None, None, None, None, None)
        i, a = achado
        return tuple(m[:13]) + (i, a["nome"], a["mime"], a["tamanho"], a["situacao"])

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
                "editado_em", "apagado_em", "cita_autor", "cita_texto", "cita_apagada",
                "id_anexo", "anexo_nome", "anexo_mime", "anexo_tamanho", "anexo_situacao")


class _Repo(ChatRepositoryMixin, ChatDiretasRepositoryMixin, ChatCurtidasRepositoryMixin, ChatBuscaRepositoryMixin):
    _chat_v072_ok = True

    def __init__(self, db):
        self.db = db
        self.cursor_atual = None
        self.settings = db.get("settings")

    def _connect(self):
        self.cursor_atual = _Cursor(self.db)
        return self.cursor_atual


def _msg(i, canal=1, autor="bia", apagada=None, criado=datetime(2026, 11, 13, 12, 0)):
    return (i, canal, autor, "Bia Souza", "Operadora", f"msg {i}", None, criado, None, apagada, None, None, None, None, None, None, None, None)


@pytest.fixture
def db(monkeypatch, tmp_path):
    import rh_api.repositories.chat as chat_repo

    monkeypatch.setattr(chat_repo, "_semeado_em", 0.0)
    desligadas: set[str] = set()
    monkeypatch.setattr(ChatRepositoryMixin, "_chat_funcao_ligada", staticmethod(lambda u: u not in desligadas))
    return {
        "unidades": [("BRAVA", "Brava"), ("CRF", "CRF / Flamengo"), ("TI", "Tecnologia")],
        "vinculos": {10: ["CRF"], 11: []},
        "canais": [_canal(1, "CRF", "Geral", padrao=True), _canal(2, "BRAVA", "Geral", padrao=True),
                   _canal(3, "CRF", "Avisos", "comunicados", '["gestor"]'), _canal(4, "TI", "Geral", padrao=True)],
        "perfis": {"supervisor": "Supervisor", "gestor": "Gestor", "operador": "Operador", "qualidade": "Qualidade",
                   "administrador": "Administrador", "tecnico_pleno": "Técnico Pleno"},
        "pessoas": {("CRF", "supervisor"): 2, ("CRF", "operador"): 10, ("CRF", "gestor"): 1, ("BRAVA", "operador"): 5},
        "mensagens": [],
        "historico": [],
        "leitura": {},
        "commits": 0,
        "desligadas": desligadas,
        "anexos": {},
        "notificacoes": [],
        "usuarios": {},
        "supervisores": set(),
        "membros": [],
        "regras": {},
        "curtidas": {},
        "settings": SimpleNamespace(training_upload_dir=str(tmp_path)),
    }


def test_supervisor_ve_so_canais_da_sua_unidade_e_gestor_ve_todos(db):
    repo = _Repo(db)
    meus = repo.chat_listar_canais(_user("supervisor", uid=10))
    assert [(c["unidade"], c["nome"]) for c in meus["canais"]] == [("CRF", "Geral"), ("CRF", "Avisos")]
    assert meus["eu"] == {"id": 10, "login": "ana", "nome": "Ana Lima", "cargo": "Supervisora", "iniciais": "AL", "avatar": ""}
    # Gestor tem escopo global, mas o chat mostra SÓ a operação ativa (07/12/2026): sem operação = nada; com ela, só os dela.
    assert repo.chat_listar_canais(_user("gestor", uid=99))["canais"] == []
    for operacao, esperados in (("CRF", {1, 3}), ("BRAVA", {2}), ("TI", {4})):
        assert {c["id"] for c in repo.chat_listar_canais(_user("gestor", uid=99), operacao)["canais"]} == esperados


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
    adm = _user("administrador", uid=1, perms=("chat.usar", "chat.administrar"))
    assert {c["id"] for c in repo.chat_listar_canais(adm, "BRAVA")["canais"]} == {2}
    assert {c["id"] for c in repo.chat_listar_canais(adm, "TI")["canais"]} == {4}
    assert repo.chat_listar_canais(adm, "CRF")["canais"] == []  # desligada na CRF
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
    assert saida["anexo"] is None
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
    monkeypatch.setattr(rota, "get_repository", lambda: type("R", (), {"chat_ids_canais": staticmethod(lambda u, operacao="": canais_por_login.get(u.username, []))})())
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


# ------------------------------------------------------------------ Etapa 2: canais configuráveis, só leitura, editar
SUP = dict(perfil="supervisor", uid=10)
ADMIN = _user("administrador", uid=1, login="adm", perms=("chat.usar", "chat.administrar"))


def test_migration_v073_e_gerada_do_mesmo_ddl_e_aditiva():
    from rh_api.repositories.chat_schema_v073 import render_migration_sql as m73
    from rh_api.repositories.chat_schema_v073 import render_rollback_sql as rb73
    from rh_api.repositories.chat_schema_v073 import schema_statements as st73

    assert (MIGRATIONS / "V083__chat_canais_edicao.sql").read_text(encoding="utf-8") == m73()
    assert (MIGRATIONS / "V083__chat_canais_edicao.rollback.sql").read_text(encoding="utf-8") == rb73()
    sql = m73()
    assert all(ord(c) < 128 for c in sql) and "DROP " not in sql.upper() and "DELETE " not in sql.upper()
    assert all(s.lstrip().startswith("IF ") for s in st73())
    for coluna in ("quem_ve", "permite_anexos", "padrao", "arquivado_em"):
        assert f"ADD {coluna} " in sql
    assert "DF_chat_canais_permite_anexos DEFAULT 1" in sql  # anexos começam permitidos
    assert "CREATE TABLE dbo.chat_mensagens_historico" in sql


def test_validar_canal_regras_de_configuracao():
    validos = {"supervisor", "gestor", "operador"}
    ok = r.validar_canal({"nome": "  Avisos  da  escala ", "tipo": "comunicados", "quem_envia": ["gestor"]}, perfis_validos=validos)
    assert ok == {"nome": "Avisos da escala", "tipo": "comunicados", "quem_ve": None, "quem_envia": frozenset({"gestor"}), "permite_anexos": True,
                  "ve_pessoas": frozenset(), "ve_equipes": frozenset(), "envia_pessoas": frozenset(), "envia_equipes": frozenset()}
    casos = [
        ({"nome": ""}, "nome"), ({"nome": "geral"}, "Geral"), ({"nome": "x" * 81}, "80"),
        ({"nome": "A", "tipo": "forum"}, "Tipo"), ({"nome": "A", "tipo": "comunicados"}, "quem envia"),
        ({"nome": "A", "quem_ve": []}, "ao menos um"), ({"nome": "A", "quem_ve": ["diretor"]}, "desconhecido"),
        ({"nome": "A", "quem_ve": ["operador"], "quem_envia": ["gestor"]}, "entre quem vê"),
        ({"nome": "A", "permite_anexos": "sim"}, "anexos"),
    ]
    for dados, trecho in casos:
        with pytest.raises(r.ConfigInvalida) as exc:
            r.validar_canal(dados, perfis_validos=validos)
        assert trecho.lower() in str(exc.value).lower(), (dados, str(exc.value))


def test_geral_agora_pode_ser_editado_com_as_mesmas_regras_dos_outros_canais():
    """13/dez/2026: quem administra edita o Geral (nome, tipo, quem vê, quem envia, anexos). Arquivar continua proibido."""
    validos = {"supervisor", "gestor"}
    ok = r.validar_canal({"nome": "Todos", "quem_ve": ["supervisor", "gestor"], "quem_envia": ["supervisor"], "permite_anexos": False},
                         perfis_validos=validos, padrao=True)
    assert ok["nome"] == "Todos" and ok["quem_envia"] == frozenset({"supervisor"}) and ok["permite_anexos"] is False
    assert r.validar_canal({"nome": "Geral"}, perfis_validos=validos, padrao=True)["nome"] == "Geral"  # manter o nome continua valendo
    for dados in ({"nome": ""}, {"nome": "Geral", "quem_envia": ["supervisor"], "quem_ve": ["gestor"]}):
        with pytest.raises(r.ConfigInvalida):
            r.validar_canal(dados, perfis_validos=validos, padrao=True)
    with pytest.raises(r.ConfigInvalida):  # "Geral" segue reservado para canal comum
        r.validar_canal({"nome": "geral"}, perfis_validos=validos)


def test_semente_do_geral_reconhece_o_geral_renomeado():
    from rh_api.repositories.chat import SQL_SEMEAR_GERAL_V073

    assert "c.padrao = 1" in SQL_SEMEAR_GERAL_V073


def test_quem_ve_por_perfil_esconde_o_canal(db):
    db["canais"].append(_canal(5, "CRF", "Liderança", quem_ve='["gestor", "supervisor"]'))
    repo = _Repo(db)
    meus = {c["nome"]: c for c in repo.chat_listar_canais(_user(**SUP))["canais"]}
    assert set(meus) == {"Geral", "Avisos", "Liderança"}
    assert meus["Liderança"]["pessoas"] == 3 and meus["Geral"]["pessoas"] == 13  # supervisores + gestor; todos da CRF
    assert [x["id"] for x in meus["Liderança"]["quem_ve"]] == ["gestor", "supervisor"]
    db["vinculos"][30] = ["CRF"]
    operador = _user("operador", uid=30, login="bia")
    assert {c["nome"] for c in repo.chat_listar_canais(operador)["canais"]} == {"Geral", "Avisos"}
    with pytest.raises(HTTPException) as exc:
        repo.chat_mensagens(operador, 5)
    assert exc.value.status_code == 404  # quem não vê o canal nem sabe que ele existe


def test_quem_so_le_nao_envia_e_a_api_diz_quem_envia(db):
    repo = _Repo(db)
    avisos = next(c for c in repo.chat_listar_canais(_user(**SUP))["canais"] if c["id"] == 3)
    assert avisos["pode_enviar"] is False and avisos["quem_envia"] == [{"id": "gestor", "nome": "Gestor"}]
    assert avisos["todos_enviam"] is False and avisos["permite_anexos"] is True and avisos["padrao"] is False
    with pytest.raises(HTTPException) as exc:
        repo.chat_enviar(_user(**SUP), 3, "posso?")
    assert exc.value.status_code == 403


def test_editar_so_o_autor_no_prazo_e_grava_historico(db):
    from datetime import timedelta

    db["mensagens"] = [_msg(1, autor="ana", criado=AGORA - timedelta(minutes=5)), _msg(2, autor="ana", criado=AGORA - timedelta(minutes=16)),
                       _msg(3, autor="bia", criado=AGORA - timedelta(minutes=1))]
    repo = _Repo(db)
    editada = repo.chat_editar(_user(**SUP), 1, "  msg 1 corrigida ")
    assert editada["texto"] == "msg 1 corrigida" and editada["editada"] is True
    assert db["historico"] == [(1, "msg 1", "ana")]
    assert editada["pode_editar_ate"] == "2026-11-13T13:10:00Z"
    with pytest.raises(HTTPException) as fora_do_prazo:
        repo.chat_editar(_user(**SUP), 2, "tarde demais")
    assert fora_do_prazo.value.status_code == 409 and "15 minutos" in fora_do_prazo.value.detail
    with pytest.raises(HTTPException) as de_outro:
        repo.chat_editar(_user(**SUP), 3, "não é minha")
    assert de_outro.value.status_code == 403
    repo.chat_editar(_user(**SUP), 1, "msg 1 corrigida")  # mesmo texto: não grava histórico de novo
    assert len(db["historico"]) == 1


def test_citacao_de_mensagem_de_outro_canal_e_recusada(db):
    db["mensagens"] = [_msg(1, canal=3)]
    with pytest.raises(HTTPException) as exc:
        _Repo(db).chat_enviar(_user(**SUP), 1, "respondendo", responde_a=1)
    assert exc.value.status_code == 422


def test_admin_cria_edita_arquiva_e_desarquiva_sem_apagar_mensagens(db):
    repo = _Repo(db)
    with pytest.raises(HTTPException) as sem:
        repo.chat_admin_criar(_user(**SUP), "CRF", {"nome": "Escala"})
    assert sem.value.status_code == 403
    novo = repo.chat_admin_criar(ADMIN, "CRF", {"nome": "Escala", "tipo": "comunicados", "quem_envia": ["supervisor"], "permite_anexos": False})
    assert novo["nome"] == "Escala" and novo["permite_anexos"] is False and novo["quem_envia"] == [{"id": "supervisor", "nome": "Supervisor"}]
    with pytest.raises(HTTPException) as repetido:
        repo.chat_admin_criar(ADMIN, "CRF", {"nome": "Escala"})
    assert repetido.value.status_code == 409
    antes, depois = repo.chat_admin_editar(ADMIN, novo["id"], {"nome": "Escala do mês", "quem_ve": ["supervisor", "operador"]})
    assert antes["nome"] == "Escala" and depois["nome"] == "Escala do mês" and depois["permite_anexos"] is True
    db["mensagens"] = [_msg(1, canal=novo["id"])]
    assert repo.chat_admin_arquivar(ADMIN, novo["id"], True)["arquivado"] is True
    assert novo["id"] not in {c["id"] for c in repo.chat_listar_canais(_user(**SUP))["canais"]}
    assert len(db["mensagens"]) == 1  # arquivar não apaga mensagens
    assert repo.chat_admin_arquivar(ADMIN, novo["id"], False)["arquivado"] is False
    listagem = repo.chat_admin_canais(ADMIN, "CRF")
    assert [c["nome"] for c in listagem["canais"]][0] == "Geral" and listagem["pessoas_por_perfil"]["operador"] == 10
    assert {"id": "gestor", "nome": "Gestor"} in listagem["perfis"]


def test_geral_nao_arquiva_mas_edita_na_api(db):
    repo = _Repo(db)
    with pytest.raises(HTTPException) as arquivar:
        repo.chat_admin_arquivar(ADMIN, 1, True)
    assert arquivar.value.status_code == 409
    with pytest.raises(HTTPException) as vazio:
        repo.chat_admin_editar(ADMIN, 1, {"nome": "  "})
    assert vazio.value.status_code == 422
    _antes, depois = repo.chat_admin_editar(ADMIN, 1, {"nome": "Todos da CRF", "quem_envia": ["gestor"], "permite_anexos": False})
    assert depois["nome"] == "Todos da CRF" and depois["padrao"] is True and depois["permite_anexos"] is False
    assert depois["todos_enviam"] is False and [p["id"] for p in depois["quem_envia"]] == ["gestor"]


def test_admin_fora_do_escopo_da_unidade(db):
    gestor_local = _user("supervisor", uid=10, perms=("chat.usar", "chat.administrar"))  # administra, mas só a CRF
    with pytest.raises(HTTPException) as exc:
        _Repo(db).chat_admin_criar(gestor_local, "BRAVA", {"nome": "Teste"})
    assert exc.value.status_code == 404
    assert [u["chave"] for u in _Repo(db).chat_admin_unidades(gestor_local)["unidades"]] == ["CRF"]


def test_eventos_ws_de_nova_editada_e_canais(monkeypatch):
    """As rotas avisam o hub: mensagem nova e editada só para quem vê o canal; mudança de canal para todos."""
    from rh_api.dependencies import get_current_user, get_repository
    from rh_api.main import app
    from rh_api.routers import chat as rota

    avisos = []

    async def publicar(id_canal, evento):
        avisos.append(("canal", id_canal, evento["tipo"]))

    async def publicar_todos(evento):
        avisos.append(("todos", None, evento["tipo"]))

    monkeypatch.setattr(rota.hub, "publicar", publicar)
    monkeypatch.setattr(rota.hub, "publicar_todos", publicar_todos)
    msg = {"id": 9, "id_canal": 1, "texto": "oi"}
    canal = {"id": 7, "nome": "Escala"}

    class Repo:
        chat_enviar = staticmethod(lambda *a: msg)
        chat_editar = staticmethod(lambda *a: {**msg, "texto": "oi!"})
        chat_admin_criar = staticmethod(lambda *a: canal)
        chat_admin_editar = staticmethod(lambda *a: (canal, canal))
        chat_admin_arquivar = staticmethod(lambda *a: canal)

        def record_audit_log(self, **_k):
            avisos.append(("auditoria", None, _k["acao"]))

    app.dependency_overrides[get_current_user] = lambda: ADMIN
    app.dependency_overrides[get_repository] = lambda: Repo()
    try:
        cli = TestClient(app)
        assert cli.post("/chat/canais/1/mensagens", json={"texto": "oi"}).status_code == 200
        assert cli.put("/chat/mensagens/9", json={"texto": "oi!"}).json()["texto"] == "oi!"
        assert cli.post("/chat/admin/canais", json={"unidade": "CRF", "nome": "Escala"}).status_code == 200
        assert cli.post("/chat/admin/canais/7/arquivar").status_code == 200
    finally:
        app.dependency_overrides.clear()
    assert ("canal", 1, "mensagem") in avisos and ("canal", 1, "editada") in avisos
    assert avisos.count(("todos", None, "canais")) == 2
    assert ("auditoria", None, "canal_criado") in avisos and ("auditoria", None, "canal_arquivado") in avisos


def test_ws_sync_recalcula_os_canais_na_hora(cliente):
    with cliente.websocket_connect("/chat/ws") as ws:
        ws.send_json({"tipo": "auth", "token": "valido"})
        assert ws.receive_json()["tipo"] == "pronto"
        ws.send_json({"tipo": "sync"})
        ws.send_json({"tipo": "ping"})
        assert ws.receive_json() == {"tipo": "pong"}  # a conexão segue aberta depois de recalcular


# ------------------------------------------------------------------ Etapa 3: anexos
import io as _io
import struct as _struct
import zipfile as _zipfile

from rh_api.services import chat_anexos as anx

_APP0 = b"\xff\xe0" + _struct.pack(">H", 16) + b"JFIF\x00" + b"\x01\x01\x00\x00\x01\x00\x01\x00\x00"
_EXIF = b"Exif\x00\x00GPS -22.9068 -43.1729"
_JPG = b"\xff\xd8" + _APP0 + b"\xff\xe1" + _struct.pack(">H", 2 + len(_EXIF)) + _EXIF + b"\xff\xda" + _struct.pack(">H", 8) + b"\x01\x01\x00\x00\x3f\x00" + b"\x12\x34\xff\xd9"


def _png_chunk(tipo, dados):
    return _struct.pack(">I", len(dados)) + tipo + dados + b"\x00\x00\x00\x00"


_PNG = (b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", b"\x00" * 13) + _png_chunk(b"tEXt", b"Location\x00Rio de Janeiro")
        + _png_chunk(b"IDAT", b"\x01\x02") + _png_chunk(b"IEND", b""))


def _riff_chunk(tipo, dados):
    return tipo + _struct.pack("<I", len(dados)) + dados + (b"\x00" if len(dados) % 2 else b"")


def _webp():
    corpo = _riff_chunk(b"VP8X", bytes([0x08]) + b"\x00" * 9) + _riff_chunk(b"VP8 ", b"\x00" * 10) + _riff_chunk(b"EXIF", b"GPS-LOCAL")
    return b"RIFF" + _struct.pack("<I", 4 + len(corpo)) + b"WEBP" + corpo


def _docx(macro=False):
    buf = _io.BytesIO()
    with _zipfile.ZipFile(buf, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("word/document.xml", "<w:document/>")
        if macro:
            z.writestr("word/vbaProject.bin", b"\x00macro")
    return buf.getvalue()


_PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\n%%EOF"
_DOC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 64


def test_migration_v074_e_gerada_do_mesmo_ddl_e_aditiva():
    from rh_api.repositories.chat_schema_v074 import render_migration_sql as m74
    from rh_api.repositories.chat_schema_v074 import render_rollback_sql as rb74

    assert (MIGRATIONS / "V084__chat_anexos.sql").read_text(encoding="utf-8") == m74()
    assert (MIGRATIONS / "V084__chat_anexos.rollback.sql").read_text(encoding="utf-8") == rb74()
    sql = m74()
    assert all(ord(c) < 128 for c in sql) and "DROP " not in sql.upper() and "DELETE " not in sql.upper()
    assert "CREATE TABLE dbo.chat_anexos" in sql and "situacao IN ('analise', 'liberado', 'bloqueado')" in sql
    assert "SYSUTCDATETIME()" in sql and "THROW 50000" in rb74()


def test_tipo_e_conferido_pelo_conteudo_e_limites():
    assert anx.validar("foto.jpg", _JPG).mime == "image/jpeg"
    assert anx.validar("doc.docx", _docx()).mime.endswith("wordprocessingml.document")
    assert anx.validar("antigo.doc", _DOC).mime == "application/msword"
    for nome, conteudo, trecho in [
        ("foto.png", _JPG, "conteúdo"),           # extensão falsa
        ("relatorio.pdf", b"MZ\x90\x00", "conteúdo"),  # executável com nome de PDF
        ("macro.docm", _docx(macro=True), "não aceito"),
        ("disfarce.docx", _docx(macro=True), "macro"),  # .docm renomeado
        ("planilha.xlsx", b"PK\x03\x04", "não aceito"),
        ("programa.exe", b"MZ", "não aceito"),
        ("grande.png", b"\x89PNG\r\n\x1a\n" + b"\x00" * (5 * anx.MB), "5 MB"),
        ("grande.pdf", b"%PDF" + b"\x00" * (10 * anx.MB), "10 MB"),
    ]:
        with pytest.raises(HTTPException) as exc:
            anx.validar(nome, conteudo)
        assert exc.value.status_code == 422 and trecho in exc.value.detail, (nome, exc.value.detail)
    assert anx.validar("medio.pdf", _PDF + b"\x00" * (6 * anx.MB)).tamanho > 5 * anx.MB  # documento vai até 10 MB


def test_imagens_perdem_os_metadados_de_localizacao():
    limpo = anx.sem_metadados(".jpg", _JPG)
    assert b"GPS" not in limpo and limpo.startswith(b"\xff\xd8" + _APP0) and limpo.endswith(b"\x12\x34\xff\xd9")
    png = anx.sem_metadados(".png", _PNG)
    assert b"Rio de Janeiro" not in png and b"IDAT" in png and b"IEND" in png
    webp = anx.sem_metadados(".webp", _webp())
    assert b"GPS-LOCAL" not in webp and webp[:4] == b"RIFF" and _struct.unpack("<I", webp[4:8])[0] == len(webp) - 8
    assert anx.sem_metadados(".pdf", _PDF) == _PDF


def test_canal_sem_anexos_recusa_403(db):
    db["canais"][0]["permite_anexos"] = False
    with pytest.raises(HTTPException) as exc:
        _Repo(db).chat_enviar(_user(**SUP), 1, "", anexo=("escala.pdf", _PDF))
    assert exc.value.status_code == 403
    assert not list(Path(db["settings"].training_upload_dir).rglob("*.pdf"))  # nada gravado


def test_enviar_com_anexo_grava_fora_do_banco_e_nasce_em_analise(db):
    nova = _Repo(db).chat_enviar(_user(**SUP), 1, "", anexo=("Escala Dezembro.pdf", _PDF))
    assert nova["texto"] == "" and nova["anexo"]["nome"] == "Escala Dezembro.pdf" and nova["anexo"]["situacao"] == "analise"
    gravado = db["anexos"][1]
    assert gravado["chave"].endswith(".pdf") and "Escala" not in gravado["chave"]  # nome interno UUID
    caminho = Path(db["settings"].training_upload_dir) / "chat" / gravado["chave"]
    assert caminho.read_bytes() == _PDF and len(gravado["sha"]) == 64


def test_imagem_e_gravada_reduzida_sem_metadados_e_com_sha_do_arquivo_final(db):
    import hashlib

    original = _foto("JPEG", 3000, 2000, exif_gps=True)
    _Repo(db).chat_enviar(_user(**SUP), 1, "foto da fila", anexo=("fila.jpg", original))
    gravado = db["anexos"][1]
    final = (Path(db["settings"].training_upload_dir) / "chat" / gravado["chave"]).read_bytes()
    with Image.open(_io.BytesIO(final)) as img:
        assert img.size == (1600, 1067) and img.format == "JPEG" and not img.getexif()
    assert b"Rio de Janeiro" not in final
    assert gravado["tamanho"] == len(final) < len(original) and gravado["sha"] == hashlib.sha256(final).hexdigest()


def test_analise_libera_ou_bloqueia_e_avisa_o_autor(db):
    repo = _Repo(db)
    repo.chat_enviar(_user(**SUP), 1, "", anexo=("ok.pdf", _PDF))
    liberada = repo.chat_anexo_analisar(1, analisar=lambda _c: anx.ResultadoAnalise("liberado", "Nenhuma ameaça encontrada."))
    assert liberada["anexo"]["situacao"] == "liberado" and not db["notificacoes"]
    assert repo.chat_anexo_analisar(1) is None  # já analisado: nada a fazer

    repo.chat_enviar(_user(**SUP), 1, "", anexo=("virus.pdf", _PDF))
    bloqueada = repo.chat_anexo_analisar(2, analisar=lambda _c: anx.ResultadoAnalise("bloqueado", "Ameaça encontrada pelo antivírus."))
    assert bloqueada["anexo"]["situacao"] == "bloqueado"
    raiz = Path(db["settings"].training_upload_dir)
    assert not (raiz / "chat" / db["anexos"][2]["chave"]).exists()
    assert (raiz / "chat-quarentena" / db["anexos"][2]["chave"]).exists()  # fora da pasta de download
    assert db["notificacoes"] and db["notificacoes"][0][1] == "ana"  # aviso para o autor


def test_antivirus_simulado_e_degradavel(monkeypatch, tmp_path, caplog):
    arquivo = tmp_path / "a.pdf"
    arquivo.write_bytes(_PDF)

    def rodou(codigo):
        return lambda *_a, **_k: SimpleNamespace(returncode=codigo)

    monkeypatch.setenv("RH_CHAT_ANTIVIRUS", "defender")
    assert anx.analisar_arquivo(arquivo, executar=rodou(0), localizar=lambda: "MpCmdRun.exe").situacao == "liberado"
    assert anx.analisar_arquivo(arquivo, executar=rodou(2), localizar=lambda: "MpCmdRun.exe").situacao == "bloqueado"
    assert anx.analisar_arquivo(arquivo, executar=rodou(5), localizar=lambda: "MpCmdRun.exe").situacao == "bloqueado"

    def estoura(*_a, **_k):
        raise anx.subprocess.TimeoutExpired("MpCmdRun.exe", 120)

    assert anx.analisar_arquivo(arquivo, executar=estoura, localizar=lambda: "MpCmdRun.exe").situacao == "bloqueado"
    with caplog.at_level("WARNING"):
        sem = anx.analisar_arquivo(arquivo, executar=rodou(2), localizar=lambda: None)
    assert sem.situacao == "liberado" and "não encontrado" in caplog.text  # sem Defender: libera e avisa no log
    monkeypatch.setenv("RH_CHAT_ANTIVIRUS", "desligado")
    assert anx.analisar_arquivo(arquivo, executar=rodou(2), localizar=lambda: "MpCmdRun.exe").situacao == "liberado"


def test_download_so_para_quem_ve_o_canal_e_depois_da_analise(db):
    repo = _Repo(db)
    repo.chat_enviar(_user(**SUP), 1, "", anexo=("escala.pdf", _PDF))
    with pytest.raises(HTTPException) as em_analise:
        repo.chat_anexo_para_baixar(_user(**SUP), 1)
    assert em_analise.value.status_code == 409
    repo.chat_anexo_analisar(1, analisar=lambda _c: anx.ResultadoAnalise("liberado", "ok"))
    dados = repo.chat_anexo_para_baixar(_user(**SUP), 1)
    assert dados["inline"] is True and dados["arquivo"].read() == _PDF
    dados["arquivo"].close()
    db["vinculos"][30] = ["BRAVA"]
    with pytest.raises(HTTPException) as fora:
        repo.chat_anexo_para_baixar(_user("operador", uid=30, login="bia"), 1)
    assert fora.value.status_code == 404
    repo.chat_enviar(_user(**SUP), 1, "", anexo=("ata.docx", _docx()))
    repo.chat_anexo_analisar(2, analisar=lambda _c: anx.ResultadoAnalise("liberado", "ok"))
    doc = repo.chat_anexo_para_baixar(_user(**SUP), 2)
    assert doc["inline"] is False
    doc["arquivo"].close()


def test_rota_de_download_doc_sempre_baixa_nosniff_e_auditoria():
    from rh_api.dependencies import get_current_user, get_repository
    from rh_api.main import app

    auditoria = []

    class Repo:
        def chat_anexo_para_baixar(self, _u, id_anexo, operacao=""):
            mime = "application/msword" if id_anexo == 1 else "application/pdf"
            return {"nome": "Ata da reunião.doc" if id_anexo == 1 else "escala.pdf", "mime": mime, "tamanho": 3, "id_canal": 1,
                    "inline": mime in anx.MIMES_INLINE, "arquivo": _io.BytesIO(b"abc")}

        def record_audit_log(self, **k):
            auditoria.append(k)

    app.dependency_overrides[get_current_user] = lambda: _user(**SUP)
    app.dependency_overrides[get_repository] = lambda: Repo()
    try:
        cli = TestClient(app)
        doc = cli.get("/chat/anexos/1")
        pdf = cli.get("/chat/anexos/2")
    finally:
        app.dependency_overrides.clear()
    assert doc.headers["content-disposition"].startswith("attachment;") and "Ata%20da%20reuni%C3%A3o.doc" in doc.headers["content-disposition"]
    assert pdf.headers["content-disposition"].startswith("inline;")
    assert doc.headers["x-content-type-options"] == "nosniff"
    assert [a["acao"] for a in auditoria] == ["anexo_baixado", "anexo_baixado"] and auditoria[0]["modulo"] == "Chat"


def test_rota_de_anexo_miniatura_audita_visualizado_e_baixar_audita_baixado():
    from rh_api.dependencies import get_current_user, get_repository
    from rh_api.main import app

    auditoria = []

    class Repo:
        def chat_anexo_para_baixar(self, _u, id_anexo, operacao=""):
            mime = "image/png" if id_anexo == 1 else "application/pdf"
            return {"nome": "foto.png" if id_anexo == 1 else "escala.pdf", "mime": mime, "tamanho": 3, "id_canal": 1,
                    "inline": True, "arquivo": _io.BytesIO(b"abc")}

        def record_audit_log(self, **k):
            auditoria.append(k)

    app.dependency_overrides[get_current_user] = lambda: _user(**SUP)
    app.dependency_overrides[get_repository] = lambda: Repo()
    try:
        cli = TestClient(app)
        assert cli.get("/chat/anexos/1?miniatura=1").status_code == 200  # miniatura/visor da imagem
        assert cli.get("/chat/anexos/1").status_code == 200  # botão Baixar
        assert cli.get("/chat/anexos/2?miniatura=1").status_code == 200  # não é imagem: conta como baixado
    finally:
        app.dependency_overrides.clear()
    assert [a["acao"] for a in auditoria] == ["anexo_visualizado", "anexo_baixado", "anexo_baixado"]
    assert all(a["entidade"] == "chat_anexo" and a["modulo"] == "Chat" for a in auditoria)


def test_rota_de_envio_com_anexo_dispara_a_analise_e_avisa(monkeypatch):
    from rh_api.dependencies import get_current_user, get_repository
    from rh_api.main import app
    from rh_api.routers import chat as rota

    eventos = []

    async def publicar(id_canal, evento):
        eventos.append(evento["tipo"])

    monkeypatch.setattr(rota.hub, "publicar", publicar)
    monkeypatch.setattr(rota, "analisar_anexo", lambda id_anexo: {"id": 9, "id_canal": 1, "anexo": {"id": id_anexo, "situacao": "liberado"}})

    class Repo:
        def chat_enviar(self, _u, id_canal, texto, responde_a, anexo, operacao="", mencoes=None):
            assert anexo[0] == "escala.pdf" and anexo[1] == _PDF and texto == "segue"
            return {"id": 9, "id_canal": id_canal, "texto": texto, "anexo": {"id": 4, "situacao": "analise"}}

    app.dependency_overrides[get_current_user] = lambda: _user(**SUP)
    app.dependency_overrides[get_repository] = lambda: Repo()
    try:
        resp = TestClient(app).post("/chat/canais/1/mensagens/anexo", data={"texto": "segue"}, files={"arquivo": ("escala.pdf", _PDF, "application/pdf")})
    finally:
        app.dependency_overrides.clear()
    assert resp.status_code == 200 and resp.json()["anexo"]["situacao"] == "analise"
    assert eventos == ["mensagem", "atualizada"]  # a análise roda depois da resposta e avisa a tela


# ------------------------------------------------------------------ Etapa 3: imagens com Pillow (aprovado em 13/11/2026)
from PIL import Image  # noqa: E402  (dependência do projeto desde a Etapa 3)


def _foto(formato, largura, altura, *, exif_gps=False, orientacao=None, modo="RGB"):
    img = Image.new(modo, (largura, altura), (200, 120, 40) if modo == "RGB" else (200, 120, 40, 128))
    exif = Image.Exif()
    if exif_gps:
        exif[0x010E] = "GPS -22.9068 -43.1729 Rio de Janeiro"  # ImageDescription
    if orientacao:
        exif[0x0112] = orientacao
    buf = _io.BytesIO()
    extra = {"exif": exif.tobytes()} if (exif_gps or orientacao) and formato != "PNG" else {}
    img.save(buf, formato, **extra)
    return buf.getvalue()


def _abrir(conteudo):
    img = Image.open(_io.BytesIO(conteudo))
    img.load()
    return img


@pytest.mark.parametrize("ext,formato,tamanho,esperado", [
    (".jpg", "JPEG", (4000, 3000), (1600, 1200)),
    (".webp", "WEBP", (2000, 1000), (1600, 800)),
    (".png", "PNG", (1000, 3200), (500, 1600)),
])
def test_imagem_grande_e_reduzida_mantendo_proporcao_e_formato(ext, formato, tamanho, esperado):
    final = _abrir(anx.preparar_imagem(ext, _foto(formato, *tamanho)))
    assert final.size == esperado and final.format == formato


def test_imagem_pequena_nao_e_ampliada():
    for ext, formato in ((".jpg", "JPEG"), (".png", "PNG"), (".webp", "WEBP")):
        assert _abrir(anx.preparar_imagem(ext, _foto(formato, 800, 600))).size == (800, 600)


def test_imagem_sai_sem_exif_e_girada_pela_camera():
    final = _abrir(anx.preparar_imagem(".jpg", _foto("JPEG", 300, 200, exif_gps=True, orientacao=6)))
    assert not final.getexif()  # sem EXIF (nem GPS, nem orientação)
    assert final.size == (200, 300)  # a orientação 6 (girar 90°) foi aplicada antes de jogar o EXIF fora
    webp = _abrir(anx.preparar_imagem(".webp", _foto("WEBP", 300, 200, exif_gps=True)))
    assert not webp.getexif()


def test_png_com_transparencia_continua_png():
    final = _abrir(anx.preparar_imagem(".png", _foto("PNG", 2400, 1200, modo="RGBA")))
    assert final.format == "PNG" and final.mode == "RGBA" and final.size == (1600, 800)


def _png_declarando(largura, altura):
    """PNG válido (CRC certo) que DIZ ter largura × altura: o Pillow lê o cabeçalho sem decodificar."""
    import zlib

    base = _foto("PNG", 10, 10)
    ihdr = b"IHDR" + _struct.pack(">II", largura, altura) + base[24:29]
    return base[:12] + ihdr + _struct.pack(">I", zlib.crc32(ihdr) & 0xFFFFFFFF) + base[33:]


def test_imagem_bomba_e_recusada_sem_decodificar():
    with pytest.raises(HTTPException) as exc:
        anx.preparar_imagem(".png", _png_declarando(10_000, 10_000))  # 100 MP
    assert exc.value.status_code == 422 and "megapixels" in exc.value.detail


def test_imagem_que_o_pillow_nao_abre_e_recusada(db):
    falsa = b"\xff\xd8\xff" + b"isto nao e uma foto" * 10  # passa na assinatura, mas não é JPEG de verdade
    with pytest.raises(HTTPException) as exc:
        anx.preparar_imagem(".jpg", falsa)
    assert exc.value.status_code == 422 and "inválida" in exc.value.detail
    with pytest.raises(HTTPException):
        _Repo(db).chat_enviar(_user(**SUP), 1, "", anexo=("fila.jpg", falsa))
    assert not db["mensagens"] and not list(Path(db["settings"].training_upload_dir).rglob("*.jpg"))  # nada gravado


def test_documento_nao_passa_pelo_pillow():
    assert anx.preparar_imagem(".pdf", _PDF) == _PDF


# ------------------------------------------------------------------ Etapa 4: conversa direta (DM)
@pytest.fixture
def equipe(db):
    """CRF: Ana (supervisora) com Bia e Caio na equipe; Eva (supervisora) com Dani; Gil (gestor). Brava: Fábio."""
    usuarios = {
        10: ("ana", "Ana", "Lima", "Supervisora", "supervisor"),
        30: ("bia", "Bia", "Souza", "Operadora", "operador"),
        31: ("caio", "Caio", "Reis", "Operador", "operador"),
        32: ("dani", "Dani", "Melo", "Operadora", "operador"),
        33: ("eva", "Eva", "Prado", "Supervisora", "supervisor"),
        41: ("gil", "Gil", "Rocha", "Gestor", "gestor"),
        40: ("fabio", "Fábio", "Luz", "Operador", "operador"),
    }
    db["usuarios"].update(usuarios)
    db["vinculos"].update({10: ["CRF"], 30: ["CRF"], 31: ["CRF"], 32: ["CRF"], 33: ["CRF"], 41: ["CRF"], 40: ["BRAVA"]})
    db["supervisores"].update({(30, 10), (31, 10), (32, 33)})
    return {i: _user(perfil, uid=i, login=login, nome=nome, sobrenome=sob, cargo=cargo) for i, (login, nome, sob, cargo, perfil) in usuarios.items()}


def _ids(pessoas):
    return sorted(p["id"] for p in pessoas["pessoas"])


def test_migration_v075_e_gerada_do_mesmo_ddl():
    from rh_api.repositories.chat_schema_v075 import render_migration_sql as m75
    from rh_api.repositories.chat_schema_v075 import render_rollback_sql as rb75

    assert (MIGRATIONS / "V085__chat_conversa_direta.sql").read_text(encoding="utf-8") == m75()
    assert (MIGRATIONS / "V085__chat_conversa_direta.rollback.sql").read_text(encoding="utf-8") == rb75()
    sql = m75()
    assert all(ord(c) < 128 for c in sql) and "DELETE " not in sql.upper() and "DROP TABLE" not in sql.upper()
    assert "DEFAULT 'so_supervisor'" in sql and "'conversa', 'comunicados', 'direta'" in sql
    assert "THROW 50000" in rb75()


def test_regra_de_dm_pura():
    sup = {10: {30}}
    ana, bia, caio, eva = ({"id": 10, "perfil": "supervisor"}, {"id": 30, "perfil": "operador"},
                           {"id": 31, "perfil": "operador"}, {"id": 33, "perfil": "supervisor"})
    assert not r.dm_permitida("so_supervisor", bia, caio, {30: {10}, 31: {10}})  # colega com colega
    assert r.dm_permitida("so_supervisor", bia, ana, {30: {10}}) and r.dm_permitida("so_supervisor", ana, bia, {30: {10}})
    assert r.dm_permitida("so_supervisor", ana, eva, sup)  # liderança entre si
    assert r.dm_permitida("livre", bia, caio, {}) and not r.dm_permitida("desligada", bia, ana, {30: {10}})
    assert not r.dm_permitida("livre", bia, bia, {})
    assert r.nome_dm(30, 10) == r.nome_dm(10, 30) == "dm:10:30"


def test_so_supervisor_operador_so_fala_com_o_supervisor(db, equipe):
    repo = _Repo(db)
    assert _ids(repo.chat_dm_pessoas(equipe[30])) == [10]  # Bia: só a Ana
    with pytest.raises(HTTPException) as colega:
        repo.chat_dm_abrir(equipe[30], 31)
    assert colega.value.status_code == 403
    dm = repo.chat_dm_abrir(equipe[30], 10)
    assert dm["tipo"] == "direta" and dm["pessoa"]["nome"] == "Ana Lima" and dm["pode_enviar"] and sorted(dm["logins"]) == ["ana", "bia"]
    assert repo.chat_dm_abrir(equipe[30], 10)["id"] == dm["id"]  # abrir de novo devolve a mesma DM


def test_supervisor_fala_com_a_equipe_e_com_a_lideranca(db, equipe):
    assert _ids(_Repo(db).chat_dm_pessoas(equipe[10])) == [30, 31, 33, 41]  # Bia, Caio, Eva, Gil — não a Dani (outra equipe)


def test_livre_permite_qualquer_pessoa_da_unidade(db, equipe):
    db["regras"]["CRF"] = "livre"
    repo = _Repo(db)
    assert _ids(repo.chat_dm_pessoas(equipe[30])) == [10, 31, 32, 33, 41]
    assert repo.chat_dm_abrir(equipe[30], 31)["pessoa"]["id"] == 31


def test_desligada_recusa_e_esconde_dm_existente(db, equipe):
    repo = _Repo(db)
    dm = repo.chat_dm_abrir(equipe[30], 10)
    db["regras"]["CRF"] = "desligada"
    assert repo.chat_dm_pessoas(equipe[30])["pessoas"] == []
    with pytest.raises(HTTPException) as exc:
        repo.chat_dm_abrir(equipe[30], 10)
    assert exc.value.status_code == 403
    lista = repo.chat_listar_canais(equipe[30])
    assert lista["dm_disponivel"] is False and lista["diretas"] == []
    with pytest.raises(HTTPException) as some:
        repo.chat_mensagens(equipe[30], dm["id"])
    assert some.value.status_code == 404


def test_outra_unidade_recusa_mesmo_livre(db, equipe):
    db["regras"].update({"CRF": "livre", "BRAVA": "livre"})
    with pytest.raises(HTTPException) as exc:
        _Repo(db).chat_dm_abrir(equipe[30], 40)  # Bia (CRF) com Fábio (Brava)
    assert exc.value.status_code == 403


def test_chat_da_unidade_desligado_recusa_dm(db, equipe):
    db["desligadas"].add("CRF")
    repo = _Repo(db)
    assert repo.chat_dm_pessoas(equipe[30])["pessoas"] == []
    with pytest.raises(HTTPException) as exc:
        repo.chat_dm_abrir(equipe[30], 10)
    assert exc.value.status_code == 403


def test_terceiro_nao_le_nem_recebe_dm_nem_quem_administra(db, equipe):
    repo = _Repo(db)
    dm = repo.chat_dm_abrir(equipe[30], 10)
    nova = repo.chat_enviar(equipe[30], dm["id"], "Ana, posso sair 10 min antes hoje?")
    assert nova["id_canal"] == dm["id"]
    assert dm["id"] in repo.chat_ids_canais(equipe[10]) and dm["id"] in repo.chat_ids_canais(equipe[30])
    admin = _user("administrador", uid=99, login="adm", perms=("chat.usar", "chat.administrar"))
    db["vinculos"][99] = ["CRF"]
    for intruso in (equipe[31], equipe[41], admin):
        assert dm["id"] not in repo.chat_ids_canais(intruso)  # não recebe pelo tempo real
        with pytest.raises(HTTPException) as exc:
            repo.chat_mensagens(intruso, dm["id"])
        assert exc.value.status_code == 404
        with pytest.raises(HTTPException):
            repo.chat_enviar(intruso, dm["id"], "oi")
    with pytest.raises(HTTPException) as adm:
        repo.chat_admin_editar(admin, dm["id"], {"nome": "x"})  # nem pela configuração de canais
    assert adm.value.status_code == 404
    assert dm["id"] not in {c["id"] for c in repo.chat_admin_canais(admin, "CRF")["canais"]}


def test_dm_reaproveita_mensagens_leitura_edicao_e_anexos(db, equipe):
    repo = _Repo(db)
    dm = repo.chat_dm_abrir(equipe[30], 10)
    msg = repo.chat_enviar(equipe[30], dm["id"], "", anexo=("atestado.pdf", _PDF))
    assert msg["anexo"]["situacao"] == "analise"
    listagem = repo.chat_listar_canais(equipe[10])
    direta = listagem["diretas"][0]
    assert listagem["dm_disponivel"] and direta["pessoa"]["nome"] == "Bia Souza" and direta["nao_lidas"] == 1
    assert direta["id"] not in {c["id"] for c in listagem["canais"]}  # DM não aparece entre os canais
    repo.chat_marcar_lido(equipe[10], dm["id"])
    assert repo.chat_listar_canais(equipe[10])["diretas"][0]["nao_lidas"] == 0


def test_admin_define_regra_de_dm(db, equipe):
    admin = _user("administrador", uid=99, login="adm", perms=("chat.usar", "chat.administrar"))
    repo = _Repo(db)
    assert repo.chat_admin_definir_regra_dm(admin, "CRF", "livre")["regra_anterior"] == "so_supervisor"
    assert db["regras"]["CRF"] == "livre"
    assert {u["chave"]: u["regra_dm"] for u in repo.chat_admin_unidades(admin)["unidades"]}["CRF"] == "livre"
    with pytest.raises(HTTPException) as invalida:
        repo.chat_admin_definir_regra_dm(admin, "CRF", "todos")
    assert invalida.value.status_code == 422
    with pytest.raises(HTTPException) as sem:
        repo.chat_admin_definir_regra_dm(equipe[10], "CRF", "livre")
    assert sem.value.status_code == 403


def test_admin_define_icone_do_chat_por_operacao(db, equipe):
    """13/dez/2026: o Administrador escolhe o ícone do topo por operação; só nomes da lista fixa; todos da operação o recebem."""
    from rh_api.repositories import chat_icone_schema as esquema_icone

    migracoes = Path(__file__).resolve().parents[3] / "infra" / "sql" / "migrations"
    assert (migracoes / "V097__chat_icone.sql").read_text(encoding="utf-8") == esquema_icone.render_migration_sql()
    assert (migracoes / "V097__chat_icone.rollback.sql").read_text(encoding="utf-8") == esquema_icone.render_rollback_sql()
    admin = _user("administrador", uid=99, login="adm", perms=("chat.usar", "chat.administrar"))
    repo = _Repo(db)
    assert repo.chat_listar_canais(equipe[10])["icone"] == "chat-circle"
    resultado = repo.chat_admin_definir_icone(admin, "CRF", "headset")
    assert resultado["icone_anterior"] == "chat-circle" and db["icones"]["CRF"] == "headset"
    assert repo.chat_listar_canais(equipe[10])["icone"] == "headset"
    assert {u["chave"]: u["icone"] for u in repo.chat_admin_unidades(admin)["unidades"]}["CRF"] == "headset"
    for ruim in ("<script>", "lucide-x", ""):
        with pytest.raises(HTTPException) as invalida:
            repo.chat_admin_definir_icone(admin, "CRF", ruim)
        assert invalida.value.status_code == 422
    with pytest.raises(HTTPException) as sem:
        repo.chat_admin_definir_icone(equipe[10], "CRF", "star")
    assert sem.value.status_code == 403


def test_hub_avisa_so_as_2_pessoas_da_dm():
    hub = ChatHub()
    a, b, c = _Socket(), _Socket(), _Socket()

    async def roteiro():
        await hub.entrar(Conexao(a, "ana", frozenset({1, 50})))
        await hub.entrar(Conexao(b, "bia", frozenset({1, 50})))
        await hub.entrar(Conexao(c, "caio", frozenset({1})))
        await hub.publicar(50, {"tipo": "mensagem", "id_canal": 50})
        await hub.publicar_usuarios(["ana", "bia"], {"tipo": "canais"})

    asyncio.run(roteiro())
    assert a.recebidos == b.recebidos == [{"tipo": "mensagem", "id_canal": 50}, {"tipo": "canais"}]
    assert c.recebidos == []


# ------------------------------------------------------------------ Etapa 5: curtir = li e relatório de leitura
def test_migration_v076_e_gerada_do_mesmo_ddl():
    from rh_api.repositories.chat_schema_v076 import render_migration_sql as m76
    from rh_api.repositories.chat_schema_v076 import render_rollback_sql as rb76

    assert (MIGRATIONS / "V086__chat_curtidas.sql").read_text(encoding="utf-8") == m76()
    assert (MIGRATIONS / "V086__chat_curtidas.rollback.sql").read_text(encoding="utf-8") == rb76()
    sql = m76()
    assert all(ord(c) < 128 for c in sql) and "DROP " not in sql.upper() and "DELETE " not in sql.upper()
    assert "PRIMARY KEY (id_mensagem, usuario)" in sql and "primeira_leitura_em" in sql and "THROW 50000" in rb76()


def test_curtir_e_descurtir_e_contagem_nas_mensagens(db):
    db["mensagens"] = [_msg(1, autor="bia"), _msg(2, autor="ana")]
    repo = _Repo(db)
    ana = _user(**SUP)
    assert repo.chat_curtir(ana, 1) == {"id_mensagem": 1, "id_canal": 1, "curtidas": 1, "curti": True}
    msgs = {m["id"]: m for m in repo.chat_mensagens(ana, 1)["mensagens"]}
    assert (msgs[1]["curtidas"], msgs[1]["curti"]) == (1, True) and (msgs[2]["curtidas"], msgs[2]["curti"]) == (0, False)
    assert repo.chat_curtir(ana, 1, curtir=False)["curtidas"] == 0
    assert repo.chat_curtir(ana, 1)["curtidas"] == 1  # curtir de novo volta


def test_a_propria_mensagem_nao_se_curte(db):
    db["mensagens"] = [_msg(1, autor="ana")]
    with pytest.raises(HTTPException) as exc:
        _Repo(db).chat_curtir(_user(**SUP), 1)
    assert exc.value.status_code == 422


def test_quem_so_le_curte_comunicado_e_quem_nao_ve_nao_curte(db):
    db["mensagens"] = [_msg(1, canal=3, autor="gil")]  # Avisos (comunicados): Ana só lê
    assert _Repo(db).chat_curtir(_user(**SUP), 1)["curti"] is True
    db["mensagens"].append(_msg(2, canal=2, autor="gil"))  # Brava: fora do escopo da Ana
    with pytest.raises(HTTPException) as exc:
        _Repo(db).chat_curtir(_user(**SUP), 2)
    assert exc.value.status_code == 404


def test_pendentes_so_em_comunicados_e_curtir_tira(db):
    db["mensagens"] = [_msg(1, canal=3, autor="gil"), _msg(2, canal=3, autor="gil"), _msg(3, canal=3, autor="ana"),
                       _msg(4, canal=1, autor="bia"), _msg(5, canal=3, autor="gil", apagada=datetime(2026, 11, 13))]
    repo = _Repo(db)
    ana = _user(**SUP)
    canais = {c["id"]: c for c in repo.chat_listar_canais(ana)["canais"]}
    assert canais[3]["pendentes"] == 2  # 1 e 2 (a minha e a apagada não contam)
    assert canais[1]["pendentes"] == 0  # Conversa: curtir existe, mas não gera pendente
    repo.chat_curtir(ana, 1)
    assert {c["id"]: c for c in repo.chat_listar_canais(ana)["canais"]}[3]["pendentes"] == 1
    repo.chat_curtir(ana, 1, curtir=False)  # descurtiu: volta a ser pendente
    assert {c["id"]: c for c in repo.chat_listar_canais(ana)["canais"]}[3]["pendentes"] == 2


def test_relatorio_quem_leu_e_quem_nao_leu_mesmo_descurtindo(db, equipe):
    repo = _Repo(db)
    db["mensagens"] = [_msg(1, canal=1, autor="ana")]
    repo.chat_curtir(equipe[30], 1)  # Bia leu
    repo.chat_curtir(equipe[31], 1)  # Caio leu...
    repo.chat_curtir(equipe[31], 1, curtir=False)  # ...e descurtiu: continua contando como leu
    rel = repo.chat_relatorio_leitura(equipe[10], 1)
    assert rel["total_esperado"] == 5  # Geral da CRF: todos menos a autora (Bia, Caio, Dani, Eva, Gil)
    assert {p["nome"]: p["curtida_ativa"] for p in rel["leram"]} == {"Bia Souza": True, "Caio Reis": False}
    assert [p["nome"] for p in rel["nao_leram"]] == ["Dani Melo", "Eva Prado", "Gil Rocha"]
    assert rel["leram"][0]["leu_em"] == "2026-11-13T13:00:00Z"


def test_relatorio_respeita_quem_ve_o_canal(db, equipe):
    db["canais"].append(_canal(9, "CRF", "Liderança", quem_ve='["supervisor", "gestor"]'))
    db["mensagens"] = [_msg(1, canal=9, autor="ana")]
    rel = _Repo(db).chat_relatorio_leitura(equipe[10], 1)
    assert [p["nome"] for p in rel["nao_leram"]] == ["Eva Prado", "Gil Rocha"]  # operadores não veem: não entram


def test_relatorio_so_autor_ou_admin(db, equipe):
    db["mensagens"] = [_msg(1, canal=1, autor="ana")]
    repo = _Repo(db)
    with pytest.raises(HTTPException) as outro:
        repo.chat_relatorio_leitura(equipe[30], 1)
    assert outro.value.status_code == 403
    admin = _user("administrador", uid=99, login="adm", perms=("chat.usar", "chat.administrar"))
    assert repo.chat_relatorio_leitura(admin, 1, "CRF")["total_esperado"] == 5
    with pytest.raises(HTTPException) as outra_op:  # relatório só da operação ativa
        repo.chat_relatorio_leitura(admin, 1, "BRAVA")
    assert outra_op.value.status_code == 404


def test_conversa_direta_nao_tem_relatorio(db, equipe):
    repo = _Repo(db)
    dm = repo.chat_dm_abrir(equipe[30], 10)
    msg = repo.chat_enviar(equipe[30], dm["id"], "Ana, li o comunicado.")
    with pytest.raises(HTTPException) as autor:
        repo.chat_relatorio_leitura(equipe[30], msg["id"])
    assert autor.value.status_code == 422
    admin = _user("administrador", uid=99, login="adm", perms=("chat.usar", "chat.administrar"))
    with pytest.raises(HTTPException) as adm:
        repo.chat_relatorio_leitura(admin, msg["id"])
    assert adm.value.status_code == 404
    assert repo.chat_curtir(equipe[10], msg["id"])["curti"] is True  # curtir em DM existe


def test_rotas_curtir_ws_csv_e_auditoria(monkeypatch):
    from rh_api.dependencies import get_current_user, get_repository
    from rh_api.main import app
    from rh_api.routers import chat as rota

    eventos, auditoria = [], []

    async def publicar(id_canal, evento):
        eventos.append((id_canal, evento))

    monkeypatch.setattr(rota.hub, "publicar", publicar)

    class Repo:
        def chat_curtir(self, _u, id_mensagem, curtir, operacao=""):
            return {"id_mensagem": id_mensagem, "id_canal": 3, "curtidas": 4 if curtir else 3, "curti": curtir}

        def chat_relatorio_leitura(self, _u, _id, operacao=""):
            return {"canal": {"id": 3}, "leram": [{"nome": "Bia Souza", "cargo": "Operadora", "leu_em": "2026-11-13T13:00:00Z", "curtida_ativa": True}],
                    "nao_leram": [{"nome": "=Caio", "cargo": "Operador"}]}

        def record_audit_log(self, **k):
            auditoria.append(k)

    app.dependency_overrides[get_current_user] = lambda: _user(**SUP)
    app.dependency_overrides[get_repository] = lambda: Repo()
    try:
        cli = TestClient(app)
        assert cli.post("/chat/mensagens/7/curtir").json()["curtidas"] == 4
        assert cli.delete("/chat/mensagens/7/curtir").json()["curti"] is False
        csv = cli.get("/chat/mensagens/7/leitura/exportar")
    finally:
        app.dependency_overrides.clear()
    assert eventos == [(3, {"tipo": "curtida", "id_canal": 3, "id_mensagem": 7, "curtidas": 4}),
                       (3, {"tipo": "curtida", "id_canal": 3, "id_mensagem": 7, "curtidas": 3})]  # só a contagem, só o canal
    corpo = csv.content.decode("utf-8-sig")
    assert csv.headers["content-disposition"].startswith("attachment;") and "chat-leitura-mensagem-7" in csv.headers["content-disposition"]
    assert "Bia Souza;Operadora;Leu" in corpo and "Não leu" in corpo and ";=Caio" not in corpo  # fórmula neutralizada
    assert auditoria and auditoria[0]["acao"] == "leitura_exportada" and auditoria[0]["modulo"] == "Chat"


# ------------------------------------------------------------------ Etapa 6: busca de mensagens
from datetime import datetime as _dt  # noqa: E402


def _msg_texto(i, canal, texto, autor="bia", quando=None):
    return (i, canal, autor, "Bia Souza", "Operadora", texto, None, quando or datetime.now(), None, None, None, None, None, None, None, None, None, None)


def test_trecho_e_destaques_sem_acento_e_maiuscula():
    from rh_api.repositories.chat_busca import trecho_com_destaques

    trecho, destaques = trecho_com_destaques("A reunião de ÁREA será às 10h; área técnica também.", "area")
    assert [trecho[i:j] for i, j in destaques] == ["ÁREA", "área"]
    longo = "x" * 300 + " escala nova " + "y" * 300
    trecho, destaques = trecho_com_destaques(longo, "escala")
    assert trecho.startswith("…") and trecho.endswith("…") and len(trecho) <= 142
    assert [trecho[i:j] for i, j in destaques] == ["escala"]


def test_escape_dos_curingas_do_like():
    from rh_api.repositories.chat_busca import escapar_like

    assert escapar_like("50%_[a]\\") == "50\\%\\_\\[a]\\\\"


def test_busca_so_acha_no_que_a_pessoa_ve(db, equipe):
    db["canais"].append(_canal(9, "CRF", "Liderança", quem_ve='["gestor"]'))
    repo = _Repo(db)
    dm_alheia = repo.chat_dm_abrir(equipe[31], 10)  # Caio e Ana
    db["mensagens"] = [
        _msg_texto(1, 1, "Escala de dezembro publicada"),          # Geral CRF: Bia vê
        _msg_texto(2, 2, "Escala da Brava"),                        # Brava: fora
        _msg_texto(3, 9, "Escala da liderança"),                    # só gestor vê
        _msg_texto(4, dm_alheia["id"], "Escala particular", "caio"),  # DM de terceiros
        _msg_texto(5, 1, "escala antiga", quando=_dt(2026, 1, 1)),  # fora dos 90 dias
    ]
    achou = repo.chat_buscar(equipe[30], "escala")
    assert [r["id"] for r in achou["resultados"]] == [1] and achou["proximo"] is None
    assert achou["resultados"][0]["canal"]["nome"] == "Geral"
    assert [r["id"] for r in repo.chat_buscar(equipe[30], "escala", desde="2025-12-01")["resultados"]] == [5, 1]
    assert [r["id"] for r in repo.chat_buscar(equipe[31], "escala")["resultados"]] == [4, 1]  # o Caio vê a DM dele
    assert repo.chat_buscar(equipe[30], "escala", canal=2)["resultados"] == []  # canal pedido que não vê: nada
    db["desligadas"].add("CRF")
    assert repo.chat_buscar(equipe[30], "escala")["resultados"] == []  # Unidade com Chat desligado


def test_busca_sem_acento_maiuscula_e_curinga_literal(db):
    db["mensagens"] = [_msg_texto(1, 1, "Reunião da ÁREA técnica"), _msg_texto(2, 1, "Meta de 50% batida"), _msg_texto(3, 1, "Meta de 500 atendimentos")]
    repo = _Repo(db)
    assert [r["id"] for r in repo.chat_buscar(_user(**SUP), "REUNIAO da area")["resultados"]] == [1]
    assert [r["id"] for r in repo.chat_buscar(_user(**SUP), "50%")["resultados"]] == [2]  # % é literal, não curinga
    with pytest.raises(HTTPException) as curto:
        repo.chat_buscar(_user(**SUP), " a ")
    assert curto.value.status_code == 422


def test_busca_paginada_de_20_em_20_com_cursor(db):
    db["mensagens"] = [_msg_texto(i, 1, f"plantão {i}") for i in range(1, 46)]
    repo = _Repo(db)
    p1 = repo.chat_buscar(_user(**SUP), "plantao")
    p2 = repo.chat_buscar(_user(**SUP), "plantao", antes_de=p1["proximo"])
    p3 = repo.chat_buscar(_user(**SUP), "plantao", antes_de=p2["proximo"])
    assert [len(p["resultados"]) for p in (p1, p2, p3)] == [20, 20, 5]
    assert p1["resultados"][0]["id"] == 45 and p3["resultados"][-1]["id"] == 1 and p3["proximo"] is None


def test_busca_ignora_apagada_e_anexo_bloqueado(db):
    db["mensagens"] = [_msg_texto(1, 1, ""), _msg_texto(2, 1, ""), _msg(3, apagada=datetime(2026, 11, 13))]
    db["anexos"] = {1: {"id_mensagem": 1, "nome": "escala-dezembro.pdf", "situacao": "liberado"},
                    2: {"id_mensagem": 2, "nome": "escala-virus.pdf", "situacao": "bloqueado"}}
    achou = _Repo(db).chat_buscar(_user(**SUP), "escala")
    assert [r["id"] for r in achou["resultados"]] == [1] and achou["resultados"][0]["no_anexo"] is True
    assert _Repo(db).chat_buscar(_user(**SUP), "msg 3")["resultados"] == []


def test_em_volta_de_com_permissao(db):
    db["mensagens"] = [_msg(i) for i in range(1, 61)] + [_msg(61, canal=2)]
    repo = _Repo(db)
    meio = repo.chat_mensagens_em_volta(_user(**SUP), 1, 30)
    ids = [m["id"] for m in meio["mensagens"]]
    assert ids == list(range(5, 56)) and meio["tem_mais"] and meio["tem_depois"] and meio["em_volta_de"] == 30
    assert [m["id"] for m in repo.chat_mensagens_em_volta(_user(**SUP), 1, 58)["mensagens"]][-1] == 60
    for canal, alvo in ((1, 61), (2, 61)):  # mensagem de outro canal / canal que não vê
        with pytest.raises(HTTPException) as exc:
            repo.chat_mensagens_em_volta(_user(**SUP), canal, alvo)
        assert exc.value.status_code == 404


# ------------------------------------------------------------------ "Pessoas específicas" (V100, 29/dez/2026)
def test_migration_v100_e_gerada_do_mesmo_ddl():
    from rh_api.repositories import chat_dm_especificas_schema as esquema

    assert (MIGRATIONS / "V100__chat_dm_especificas.sql").read_text(encoding="utf-8") == esquema.render_migration_sql()
    assert (MIGRATIONS / "V100__chat_dm_especificas.rollback.sql").read_text(encoding="utf-8") == esquema.render_rollback_sql()
    sql = esquema.render_migration_sql()
    assert all(ord(c) < 128 for c in sql) and "DELETE " not in sql.upper() and "DROP TABLE" not in sql.upper() and "UPDATE " not in sql.upper()
    assert "'so_supervisor', 'especificas', 'livre', 'desligada'" in sql and "dm_pessoas" in sql and "dm_perfis" in sql


def test_regra_especificas_pura():
    ana, bia, caio, gui = ({"id": 10, "perfil": "supervisor"}, {"id": 30, "perfil": "operador"},
                           {"id": 31, "perfil": "operador"}, {"id": 50, "perfil": "bko"})
    sup = {30: {10}, 31: {10}}
    assert r.regra_dm_valida("so_supervisor") == "especificas" and r.regra_dm_valida("especificas") == "especificas"
    # sem ninguém escolhido: igual ao so_supervisor
    assert not r.dm_permitida("especificas", gui, bia, sup, {"pessoas": set(), "perfis": set()})
    # BKO escolhido por cargo: fala com qualquer um da Unidade (nos dois sentidos); os demais seguem a regra do supervisor
    escolhidos = {"pessoas": set(), "perfis": {"bko"}}
    assert r.dm_permitida("especificas", gui, bia, sup, escolhidos) and r.dm_permitida("especificas", bia, gui, sup, escolhidos)
    assert not r.dm_permitida("especificas", bia, caio, sup, escolhidos) and r.dm_permitida("especificas", bia, ana, sup, escolhidos)
    # escolhido por pessoa
    assert r.dm_permitida("especificas", bia, caio, sup, {"pessoas": {31}, "perfis": set()})
    assert not r.dm_permitida("especificas", gui, gui, sup, escolhidos)
    assert r.dm_habilitados_validos([3, "3", 1], ["bko", " bko ", ""]) == ([1, 3], ["bko"])
    with pytest.raises(r.ConfigInvalida):
        r.dm_habilitados_validos(["x"], [])


def test_admin_escolhe_pessoas_e_cargos_da_conversa_direta(db, equipe):
    admin = _user("administrador", uid=99, login="adm", perms=("chat.usar", "chat.administrar"))
    repo = _Repo(db)
    assert _ids(repo.chat_dm_pessoas(equipe[30])) == [10]  # Bia só vê a Ana
    resultado = repo.chat_admin_definir_regra_dm(admin, "CRF", "especificas", pessoas=[31], perfis=[])
    assert resultado["regra_dm"] == "especificas" and resultado["pessoas"] == [31]
    assert db["habilitados"]["CRF"][0] == "[31]" and db["habilitados"]["CRF"][1] is None
    assert 31 in _ids(repo.chat_dm_pessoas(equipe[30]))  # Bia agora fala com o Caio
    assert repo.chat_dm_abrir(equipe[30], 31)["tipo"] == "direta"
    lista = {u["chave"]: u for u in repo.chat_admin_unidades(admin)["unidades"]}["CRF"]
    assert lista["regra_dm"] == "especificas" and lista["dm_pessoas"] == [31] and lista["dm_perfis"] == []
    with pytest.raises(HTTPException) as fora:
        repo.chat_admin_definir_regra_dm(admin, "CRF", "especificas", pessoas=[9999])
    assert fora.value.status_code == 422
    # voltar a "livre" limpa a lista; regra antiga so_supervisor aparece como especificas na tela
    assert repo.chat_admin_definir_regra_dm(admin, "CRF", "livre", pessoas=[31])["pessoas"] == []
    db["regras"]["CRF"] = "so_supervisor"
    db["habilitados"].pop("CRF", None)
    assert {u["chave"]: u for u in repo.chat_admin_unidades(admin)["unidades"]}["CRF"]["regra_dm"] == "especificas"
    assert _ids(repo.chat_dm_pessoas(equipe[30])) == [10]  # legado continua igual

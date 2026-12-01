"""Chat interno, Etapa 7 (V077, 14/nov/2026): prazo de guarda das mensagens. Migration do mesmo DDL do bootstrap, regras do
prazo, só o Administrador muda, encurtar pede confirmação, e a rotina grava o ZIP (sem arquivos) ANTES de apagar."""

from __future__ import annotations

import json
import os
import zipfile
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("RH_SESSION_SECRET_KEY", "teste")

import pytest
from fastapi import HTTPException

from rh_api.auth import AuthenticatedUser
from rh_api.repositories.chat_retencao import ChatRetencaoRepositoryMixin
from rh_api.repositories.chat_schema_v077 import render_migration_sql, render_rollback_sql, schema_statements
from rh_api.services import chat_retencao as ret

MIGRATIONS = Path(__file__).resolve().parents[3] / "infra" / "sql" / "migrations"
AGORA = datetime(2026, 11, 14, 12, 0, 0)


def _user(perfil="administrador", perms=("chat.usar", "chat.administrar")):
    return AuthenticatedUser(username="adm", id_usuario=1, nome="Adm", sobrenome="", cargo="", perfil=perfil, permissions=frozenset(perms))


# ------------------------------------------------------------------ migration
def test_migration_v077_e_gerada_do_mesmo_ddl():
    assert (MIGRATIONS / "V084__chat_retencao.sql").read_text(encoding="utf-8") == render_migration_sql()
    assert (MIGRATIONS / "V084__chat_retencao.rollback.sql").read_text(encoding="utf-8") == render_rollback_sql()
    sql = render_migration_sql()
    assert all(ord(c) < 128 for c in sql) and "DROP " not in sql.upper() and "DELETE " not in sql.upper()
    assert all(s.lstrip().startswith("IF ") for s in schema_statements())
    assert "DEFAULT 4" in sql and "retencao_meses IN (2, 4, 6, 12)" in sql and "VALUES (1, 4)" in sql


# ------------------------------------------------------------------ regras puras
def test_corte_subtrai_meses_e_trata_fim_de_mes():
    assert ret.corte(AGORA, 4) == datetime(2026, 7, 14, 12, 0, 0)
    assert ret.corte(datetime(2026, 5, 31, 3, 0), 3) == datetime(2026, 2, 28, 3, 0)
    assert ret.corte(datetime(2026, 1, 10), 2) == datetime(2025, 11, 10)


@pytest.mark.parametrize("valor", [0, 1, 3, 5, 24, "x", None])
def test_prazo_fora_das_opcoes_e_recusado(valor):
    with pytest.raises(ret.PrazoInvalido):
        ret.meses_validos(valor)


def test_zip_tem_texto_e_dados_mas_nao_a_chave_do_arquivo(tmp_path):
    registros = ret.montar_registros(
        [{"id_mensagem": 1, "texto": "oi", "criado_em": datetime(2026, 1, 1)}],
        [{"id_mensagem": 1, "texto_anterior": "o", "editado_por": "ana", "editado_em": datetime(2026, 1, 1, 1)}],
        [{"id_mensagem": 1, "usuario": "bia", "ativo": True}],
        [{"id_mensagem": 1, "id_anexo": 9, "nome_original": "a.pdf", "chave": "chat/x.pdf", "tamanho": 10}],
    )
    destino = ret.gravar_arquivo(tmp_path, registros, agora=AGORA, corte_em=ret.corte(AGORA, 4), meses=4)
    assert destino.exists() and not list(tmp_path.glob("*.parcial"))
    with zipfile.ZipFile(destino) as z:
        dados = json.loads(z.read(z.namelist()[0]))
    m = dados["mensagens"][0]
    assert dados["total"] == 1 and m["texto"] == "oi" and m["criado_em"] == "2026-01-01T00:00:00Z"
    assert m["historico_edicoes"][0]["texto_anterior"] == "o" and m["curtidas"][0]["usuario"] == "bia"
    assert m["anexos"] == [{"id_anexo": 9, "nome_original": "a.pdf", "tamanho": 10}]


def test_zips_com_mais_de_12_meses_saem_do_servidor(tmp_path):
    velho = tmp_path / "chat_mensagens_20251101_040000_000.zip"
    novo = tmp_path / "chat_mensagens_20260101_040000_000.zip"
    velho.write_bytes(b"x")
    novo.write_bytes(b"x")
    assert ret.limpar_arquivos_antigos(tmp_path, AGORA) == [velho.name]
    assert novo.exists() and not velho.exists()


# ------------------------------------------------------------------ repositório com banco falso
class _Cursor:
    def __init__(self, db):
        self.db, self.description, self._linhas, self.connection = db, None, [], SimpleNamespace(commit=lambda: None)

    def _resultado(self, colunas, linhas):
        self.description = [(c,) for c in colunas]
        self._linhas = linhas

    def execute(self, sql, params=()):
        db, p = self.db, list(params)
        if sql.startswith("SELECT retencao_meses"):
            self._resultado(["retencao_meses", "atualizado_por", "atualizado_em"], [(db["meses"], None, None)])
        elif sql.startswith("SELECT COUNT(*)"):
            vencidas = [m for m in db["mensagens"] if m["criado_em"] < p[0]]
            anexos = [a for a in db["anexos"] if any(m["id_mensagem"] == a["id_mensagem"] for m in vencidas)]
            self._resultado(["a", "b"], [(len(vencidas), len(anexos))])
        elif sql.startswith("UPDATE dbo.chat_config"):
            db["meses"] = p[0]
        elif sql.startswith("SELECT TOP (") and "FROM dbo.chat_mensagens m" in sql:
            cols = ["id_mensagem", "id_canal", "unidade", "canal_nome", "canal_tipo", "texto", "responde_a", "criado_em"]
            linhas = [(m["id_mensagem"], 1, "op1", "Geral", "conversa", m["texto"], m.get("responde_a"), m["criado_em"])
                      for m in sorted(db["mensagens"], key=lambda m: m["id_mensagem"]) if m["criado_em"] < p[0]]
            self._resultado(cols, linhas[:ret.LOTE])
        elif "FROM dbo.chat_mensagens_historico" in sql or "FROM dbo.chat_curtidas" in sql:
            self._resultado(["id_mensagem"], [])
        elif "FROM dbo.chat_anexos" in sql and sql.startswith("SELECT"):
            cols = ["id_anexo", "id_mensagem", "nome_original", "chave"]
            self._resultado(cols, [(a["id_anexo"], a["id_mensagem"], a["nome"], a["chave"]) for a in db["anexos"] if a["id_mensagem"] in p])
        elif sql.startswith("UPDATE dbo.chat_mensagens SET responde_a = NULL"):
            for m in db["mensagens"]:
                if m.get("responde_a") in p:
                    m["responde_a"] = None
        elif sql.startswith("DELETE FROM dbo.chat_anexos"):
            if db.get("falhar_ao_apagar"):
                raise RuntimeError("banco caiu")
            db["anexos"] = [a for a in db["anexos"] if a["id_mensagem"] not in p]
        elif sql.startswith("DELETE FROM dbo.chat_mensagens WHERE"):
            db["mensagens"] = [m for m in db["mensagens"] if m["id_mensagem"] not in p]
        elif sql.startswith("DELETE"):
            pass
        elif sql.startswith("INSERT INTO dbo.chat_retencao_execucoes"):
            db["execucoes"].append(p)
        elif sql.startswith("SELECT TOP 5"):
            self._resultado(["executado_em"], [])
        else:  # pragma: no cover - consulta nova sem simulação
            raise AssertionError(sql)

    def fetchone(self):
        return self._linhas[0] if self._linhas else None

    def fetchall(self):
        return list(self._linhas)


class _Conn:
    def __init__(self, db):
        self.db = db

    def cursor(self):
        return _Cursor(self.db)

    def commit(self):
        self.db["commits"] += 1

    def rollback(self):
        self.db["rollbacks"] += 1

    def close(self):
        pass


class _Arquivos:
    def __init__(self, apagados):
        self.apagados = apagados

    def delete(self, chave):
        self.apagados.append(chave)


class _Repo(ChatRetencaoRepositoryMixin):
    def __init__(self, db, tmp_path):
        self.db, self.settings = db, SimpleNamespace(training_upload_dir=str(tmp_path / "training-uploads"))

    def _chat_abrir(self):
        conn = _Conn(self.db)
        return conn, conn.cursor()


@pytest.fixture
def db(monkeypatch):
    apagados: list[str] = []
    from rh_api.services import chat_anexos

    monkeypatch.setattr(chat_anexos, "armazenamento", lambda s: _Arquivos(apagados))
    monkeypatch.setattr(chat_anexos, "quarentena", lambda s: _Arquivos([]))
    return {
        "meses": 4, "commits": 0, "rollbacks": 0, "execucoes": [], "arquivos_apagados": apagados,
        "mensagens": [
            {"id_mensagem": 1, "texto": "velha", "criado_em": datetime(2026, 6, 1)},
            {"id_mensagem": 2, "texto": "nova", "criado_em": datetime(2026, 10, 1), "responde_a": 1},
        ],
        "anexos": [{"id_anexo": 7, "id_mensagem": 1, "nome": "foto.png", "chave": "chat/foto.png"}],
    }


@pytest.mark.parametrize("user", [_user(perfil="gestor"), _user(perms=("chat.usar",))])
def test_so_o_administrador_ve_e_muda_o_prazo(db, tmp_path, user):
    repo = _Repo(db, tmp_path)
    for chamada in (lambda: repo.chat_retencao_config(user), lambda: repo.chat_retencao_definir(user, 6)):
        with pytest.raises(HTTPException) as erro:
            chamada()
        assert erro.value.status_code == 403
    assert db["meses"] == 4


def test_encurtar_com_mensagens_vencidas_pede_confirmacao(db, tmp_path):
    repo = _Repo(db, tmp_path)
    assert repo.chat_retencao_previa(_user(), 2, agora=AGORA)["mensagens"] == 1
    with pytest.raises(HTTPException) as erro:
        repo.chat_retencao_definir(_user(), 2, agora=AGORA)
    assert erro.value.status_code == 409 and "1 mensagem" in erro.value.detail and db["meses"] == 4
    assert repo.chat_retencao_definir(_user(), 2, True, agora=AGORA) == {"retencao_meses": 2, "anterior": 4, "a_apagar": 1}
    assert repo.chat_retencao_definir(_user(), 12, agora=AGORA)["anterior"] == 2  # aumentar não pede confirmação


def test_rotina_grava_zip_e_depois_apaga_so_as_vencidas(db, tmp_path):
    resultado = _Repo(db, tmp_path).chat_executar_retencao(agora=AGORA)
    assert resultado["mensagens"] == 1 and resultado["anexos"] == 1
    assert [m["id_mensagem"] for m in db["mensagens"]] == [2] and db["mensagens"][0]["responde_a"] is None
    assert db["anexos"] == [] and db["arquivos_apagados"] == ["chat/foto.png"]
    zips = list((tmp_path / "chat-arquivo").glob("*.zip"))
    assert len(zips) == 1
    with zipfile.ZipFile(zips[0]) as z:
        conteudo = z.read(z.namelist()[0]).decode("utf-8")
    assert '"velha"' in conteudo and "foto.png" in conteudo and "chat/foto.png" not in conteudo
    assert db["execucoes"][-1][5] == "ok" and db["execucoes"][-1][2] == 1


def test_rotina_que_falha_ao_apagar_nao_deixa_zip_nem_apaga_arquivo(db, tmp_path):
    db["falhar_ao_apagar"] = True
    with pytest.raises(RuntimeError):
        _Repo(db, tmp_path).chat_executar_retencao(agora=AGORA)
    assert not list((tmp_path / "chat-arquivo").glob("*.zip")) and db["arquivos_apagados"] == []
    assert db["rollbacks"] >= 1 and db["execucoes"][-1][5] == "falha"


def test_rotina_sem_vencidas_so_registra_zero(db, tmp_path):
    db["mensagens"] = [m for m in db["mensagens"] if m["id_mensagem"] == 2]
    resultado = _Repo(db, tmp_path).chat_executar_retencao(agora=AGORA)
    assert resultado["mensagens"] == 0 and resultado["arquivos"] == [] and db["execucoes"][-1][5] == "ok"

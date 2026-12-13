"""Moderação do Chat (V094, 13/dez/2026): fechar canal, excluir/editar mensagem, exportar e permissões."""

from __future__ import annotations

import os

os.environ.setdefault("RH_SESSION_SECRET_KEY", "teste")

from datetime import datetime

import pytest
from fastapi import HTTPException
from test_chat_interno import AGORA, MIGRATIONS, _Cursor, _msg, _Repo, _user, db  # noqa: F401 - `db` é a fixture do banco falso

from rh_api import acesso_catalogo
from rh_api.rbac import PERMISSION_DEFINITIONS, ROLE_PERMISSIONS
from rh_api.repositories import chat_moderacao_schema as esquema
from rh_api.repositories.chat_moderacao import ChatModeracaoRepositoryMixin
from rh_api.services import chat_moderacao as mod
from rh_api.services import chat_regras as r

EXPORTAR, MODERAR = "chat.exportar", "chat.moderar"


class _CursorMod(_Cursor):
    def execute(self, sql, params=()):
        texto = " ".join(sql.split())
        banco = self.db
        if texto.startswith("UPDATE dbo.chat_canais SET fechado_em = COALESCE"):
            self.executados.append((sql, params))
            next(c for c in banco["canais"] if c["id_canal"] == params[2]).update(fechado_em=AGORA)
        elif texto.startswith("UPDATE dbo.chat_canais SET fechado_em = NULL"):
            self.executados.append((sql, params))
            next(c for c in banco["canais"] if c["id_canal"] == params[1]).update(fechado_em=None)
        elif texto.startswith("SELECT m.id_mensagem, m.id_canal, m.texto, m.apagado_em, c.unidade, c.tipo"):
            self.executados.append((sql, params))
            canais = {c["id_canal"]: c for c in banco["canais"]}
            self.description = [(x,) for x in ("id_mensagem", "id_canal", "texto", "apagado_em", "unidade", "tipo")]
            self._linhas = [(m[0], m[1], m[5], m[9], canais[m[1]]["unidade"], canais[m[1]]["tipo"]) for m in banco["mensagens"] if m[0] == params[0]]
        elif texto.startswith("UPDATE dbo.chat_mensagens SET apagado_em = SYSUTCDATETIME()"):
            self.executados.append((sql, params))
            for i, m in enumerate(banco["mensagens"]):
                if m[0] == params[1]:
                    banco["mensagens"][i] = (*m[:9], AGORA, *m[10:])
        else:
            super().execute(sql, params)


class _RepoMod(_Repo, ChatModeracaoRepositoryMixin):
    def _connect(self):
        self.cursor_atual = _CursorMod(self.db)
        return self.cursor_atual


def _adm(perms=(EXPORTAR, MODERAR, "chat.usar")):
    return _user("administrador", uid=1, login="adm", perms=perms)


def _recusa(codigo, funcao, *args):
    with pytest.raises(HTTPException) as exc:
        funcao(*args)
    assert exc.value.status_code == codigo, exc.value.detail


def test_catalogo_e_migration():
    for chave in (EXPORTAR, MODERAR):
        assert PERMISSION_DEFINITIONS[chave].critical
        assert {p for p, chaves in ROLE_PERMISSIONS.items() if chave in chaves} == {"administrador"}
        assert acesso_catalogo.funcao_de(chave).id == "chat"
    assert (MIGRATIONS / "V094__chat_moderacao.sql").read_text(encoding="utf-8") == esquema.render_migration_sql()
    assert (MIGRATIONS / "V094__chat_moderacao.rollback.sql").read_text(encoding="utf-8") == esquema.render_rollback_sql()
    sql = esquema.render_migration_sql()
    assert all(ord(c) < 128 for c in sql) and "DROP " not in sql.upper() and "DELETE " not in sql.upper()
    assert all(s.lstrip().startswith("IF ") for s in esquema.schema_statements())


def test_canal_fechado_ninguem_envia_mesmo_quem_poderia():
    assert r.pode_enviar("supervisor", {"ativo": True, "tipo": "conversa", "quem_envia": None, "quem_ve": None, "fechado_em": None})
    assert not r.pode_enviar("supervisor", {"ativo": True, "tipo": "conversa", "quem_envia": None, "quem_ve": None, "fechado_em": AGORA})


def test_fechar_bloqueia_envio_e_reabrir_libera(db):  # noqa: F811
    repo = _RepoMod(db)
    assert repo.chat_moderar_fechar(_adm(), 1, True)["fechado"] is True
    _recusa(403, repo.chat_enviar, _user("supervisor", uid=10), 1, "oi")
    assert repo.chat_moderar_fechar(_adm(), 1, False)["fechado"] is False
    assert repo.chat_enviar(_user("supervisor", uid=10), 1, "oi")["texto"] == "oi"


def test_sem_a_permissao_e_negado_e_exportar_nao_modera(db):  # noqa: F811
    repo = _RepoMod(db)
    _recusa(403, repo.chat_moderar_fechar, _user("supervisor", uid=10), 1, True)
    so_exporta = _adm((EXPORTAR, "chat.usar"))
    _recusa(403, repo.chat_moderar_fechar, so_exporta, 1, True)
    _recusa(403, repo.chat_moderar_excluir, so_exporta, 1)
    _recusa(403, repo.chat_moderar_editar, so_exporta, 1, "x")
    so_modera = _adm((MODERAR, "chat.usar"))
    _recusa(403, repo.chat_conversas_exportar, so_modera, {})


def test_conversa_direta_e_canal_fora_do_escopo_dao_404(db):  # noqa: F811
    db["canais"].append({**db["canais"][0], "id_canal": 9, "tipo": "direta", "nome": "dm"})
    repo = _RepoMod(db)
    _recusa(404, repo.chat_moderar_fechar, _adm(), 9, True)
    db["mensagens"] = [_msg(1, canal=9)]
    _recusa(404, repo.chat_moderar_excluir, _adm(), 1)
    # Supervisor (escopo só CRF) com a chave moderar não alcança canal da BRAVA.
    sup = _user("supervisor", uid=10, perms=(MODERAR, "chat.usar"))
    _recusa(404, repo.chat_moderar_fechar, sup, 2, True)


def test_excluir_marca_como_apagada_e_nao_devolve_o_texto(db):  # noqa: F811
    db["mensagens"] = [_msg(1, canal=1)]
    repo = _RepoMod(db)
    saida = repo.chat_moderar_excluir(_adm(), 1)
    assert saida["apagada"] is True and saida["texto"] == ""
    _recusa(409, repo.chat_moderar_excluir, _adm(), 1)


def test_filtros_datas_busca_e_csv():
    ini, fim = mod.intervalo_utc("2026-12-01", "2026-12-13")
    assert ini == datetime(2026, 12, 1, 3, 0) and fim == datetime(2026, 12, 14, 3, 0)  # dias de Brasília em UTC
    with pytest.raises(mod.FiltroInvalido):
        mod.intervalo_utc("2026-12-13", "2026-12-01")
    with pytest.raises(mod.FiltroInvalido):
        mod.intervalo_utc("13/12/2026", "")
    assert mod.like("50%_a") == "%50\\%\\_a%" and mod.like("  ") is None
    registro = {"autor": "ANA", "texto": "=SOMA(A1)", "criado_em": datetime(2026, 12, 12, 13, 12), "curtiram": ["Bia", "Caio"], "canal": "Geral", "operacao": "CRF"}
    csv_ = mod.gerar_csv([registro]).decode("utf-8-sig")
    assert csv_.splitlines()[0] == "Nome;Mensagem;Data de envio;Quem curtiu;Canal;Operação"
    assert "'=SOMA(A1)" in csv_ and "12/12/2026 10:12" in csv_ and '"Bia; Caio"' in csv_
    txt = mod.gerar_txt([registro]).decode("utf-8-sig")
    assert "[12/12/2026 10:12] ANA" in txt and "Quem curtiu: Bia; Caio" in txt


def test_rotas_exigem_permissao_na_porta():
    from rh_api.routers.chat import router

    rotas = {(m, r_.path) for r_ in router.routes if hasattr(r_, "methods") for m in r_.methods if "/moderacao" in r_.path}
    assert ("GET", "/chat/moderacao/conversas/exportar") in rotas and ("DELETE", "/chat/moderacao/mensagens/{id_mensagem}") in rotas
    assert len(rotas) == 6

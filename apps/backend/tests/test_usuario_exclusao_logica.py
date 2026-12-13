"""Exclusão lógica de usuário (05/dez/2026): token antigo recusado, filtros de situação e histórico do WFM."""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest
from fastapi import HTTPException

from rh_api import dependencies
from rh_api.auth import AuthenticatedUser
from rh_api.repositories import usuarios_status as us
from rh_api.repositories import wfm_escala
from rh_api.repositories.wfm_escala import WfmEscalaRepositoryMixin
from rh_api.services import acesso
from rh_api.services import acesso_cache as cache

MIGRATIONS = Path(__file__).resolve().parents[3] / "infra" / "sql" / "migrations"


@pytest.fixture(autouse=True)
def limpar():
    acesso.definir_carregador(lambda: acesso.EstadoModulos())
    yield
    cache.definir_carregador(None)
    acesso.definir_carregador(None)


class _Cred:
    scheme = "Bearer"
    credentials = "x"


# ---------------------------------------------------------------- sessão
@pytest.mark.parametrize("sessao_id", ["sid-web", ""])  # web (com sessão) e app/token antigo (sem sessão)
@pytest.mark.parametrize("situacao", ["Inativo", "Bloqueado", "Excluido"])
def test_token_antigo_vira_401_depois_de_desativar(monkeypatch, sessao_id, situacao):
    token_user = AuthenticatedUser(username="ana", id_usuario=5, perfil="supervisor", permissions=frozenset({"a.ver"}),
                                   sessao_id=sessao_id)
    monkeypatch.setattr(dependencies, "validate_access_token", lambda _t: token_user)
    monkeypatch.setattr(dependencies, "_refresh_monitoria_scope", lambda u, _r: u)
    estado = {"nao_ativos": {}}
    cache.definir_carregador(lambda: cache.FotoAcessos(status_nao_ativo=dict(estado["nao_ativos"]), ok=True))
    from rh_api.services import sessao_unica

    monkeypatch.setattr(sessao_unica, "conferir", lambda *_a: None)

    assert dependencies.get_current_user(_Cred(), None).id_usuario == 5  # ativo: passa
    estado["nao_ativos"] = {5: situacao}
    cache.invalidar()  # o que set_system_user_status/delete_system_user fazem neste processo
    with pytest.raises(HTTPException) as erro:
        dependencies.get_current_user(_Cred(), None)
    assert erro.value.status_code == 401
    assert erro.value.detail.startswith("SESSAO_SUBSTITUIDA:")  # a tela de login mostra o aviso


def test_sem_cache_ou_usuario_tecnico_segue_o_token(monkeypatch):
    token_user = AuthenticatedUser(username="ana", id_usuario=5, perfil="supervisor", permissions=frozenset({"a.ver"}))
    monkeypatch.setattr(dependencies, "validate_access_token", lambda _t: token_user)
    monkeypatch.setattr(dependencies, "_refresh_monitoria_scope", lambda u, _r: u)
    cache.definir_carregador(lambda: cache.FotoAcessos(status_nao_ativo={5: "Inativo"}, ok=False))
    assert dependencies.get_current_user(_Cred(), None).id_usuario == 5  # leitura falhou: não derruba ninguém
    cache.definir_carregador(lambda: cache.FotoAcessos(status_nao_ativo={None: "Inativo"}, ok=True))
    monkeypatch.setattr(dependencies, "validate_access_token", lambda _t: replace(token_user, id_usuario=None))
    assert dependencies.get_current_user(_Cred(), None).id_usuario is None


# ---------------------------------------------------------------- situação
def test_situacao_e_nome_marcado():
    assert us.situacao(None) == "ativo" and us.situacao("Ativo") == "ativo"
    assert us.situacao("Excluido") == "excluido" and us.situacao("Excluído") == "excluido"
    assert us.nome_com_situacao("Ana", "Inativo") == "Ana (inativo)"
    assert us.nome_com_situacao("Ana", "Excluido") == "Ana (excluído)"
    assert us.nome_com_situacao("Ana", "Ativo") == "Ana"


def test_filtro_de_historico_comeca_pelo_mesmo_filtro_de_ativo():
    assert wfm_escala.SQL_ATIVO_OU_COM_REGISTRO.startswith("(" + us.SQL_USUARIO_ATIVO)
    assert wfm_escala.SQL_ATIVO_OU_COM_REGISTRO.count("?") == 6


def test_v080_e_gerada_do_mesmo_codigo_e_e_ascii():
    sql = (MIGRATIONS / "V080__usuarios_exclusao_logica.sql").read_text(encoding="utf-8")
    rollback = (MIGRATIONS / "V080__usuarios_exclusao_logica.rollback.sql").read_text(encoding="utf-8")
    assert sql == us.render_migration_sql() and rollback == us.render_rollback_sql()
    assert sql.isascii() and rollback.isascii()
    assert "excluido_em" in sql and "excluido_por" in sql


# ---------------------------------------------------------------- WFM: histórico x atribuição
class _CursorWfm:
    def __init__(self, linhas):
        self.linhas = linhas
        self.sql = []
        self._rows = []

    def execute(self, sql, params=()):
        s = " ".join(str(sql).split())
        self.sql.append((s, tuple(params)))
        self._rows = self.linhas if "FROM dbo.usuarios u" in s and "usuarios_operacoes uo" in s else []
        return self

    def fetchall(self):
        return self._rows

    def fetchone(self):  # leitura do snapshot publicado (Etapa 4): sem versões neste cenário
        return None


class _RepoWfm(WfmEscalaRepositoryMixin):
    def _wfm_participantes_sql(self, operacao, cursor=None):
        return "u.perfil_id IN (?)", ("OPX", "operador")


_LINHAS = [
    (1, "ANA", "SILVA", None, None, "", "Ativo"),
    (2, "BETO", "SOUZA", None, None, "", "Inativo"),
    (3, "CAIO", "LIMA", None, None, "", "Excluido"),
]


def test_historico_inclui_quem_saiu_com_registro_marcado():
    """O SQL com `historico` só devolve inativos/excluídos que têm escala ou presença no período (o banco filtra);
    aqui conferimos o filtro pedido e a marcação do nome."""
    cursor = _CursorWfm(_LINHAS)
    user = AuthenticatedUser(username="adm", id_usuario=99, perfil="administrador")
    ops = _RepoWfm()._wfm_operadores_visiveis(cursor, user, "OPX", todos_da_escala=True, historico=(date(2026, 11, 1), date(2026, 11, 30)))
    sql, params = next(c for c in cursor.sql if "FROM dbo.usuarios u" in c[0])
    assert wfm_escala.SQL_ATIVO_OU_COM_REGISTRO.replace("  ", " ") in sql
    assert params[-6:] == ("OPX", date(2026, 11, 1), date(2026, 11, 30), "OPX", date(2026, 11, 1), date(2026, 11, 30))
    assert [(o["nome"], o["situacao"]) for o in ops] == [
        ("ANA SILVA", "ativo"), ("BETO SOUZA (inativo)", "inativo"), ("CAIO LIMA (excluído)", "excluido"),
    ]


def test_sem_historico_so_ativo_para_escalar():
    cursor = _CursorWfm([])
    _RepoWfm()._wfm_todos_operadores(cursor, "OPX")
    sql, params = cursor.sql[0]
    assert us.SQL_USUARIO_ATIVO in sql and "wfm_escala_itens" not in sql and params == ("OPX", "operador")
    cursor = _CursorWfm([])
    _RepoWfm()._wfm_todos_operadores(cursor, "OPX", incluir_inativos=True)  # só nomes (trocas antigas)
    assert us.SQL_USUARIO_ATIVO not in cursor.sql[0][0]

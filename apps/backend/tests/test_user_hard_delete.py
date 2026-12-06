"""Exclusão de usuário LÓGICA (05/dez/2026): status 'Excluido', histórico mantido, sessão encerrada, reativação pelo admin.

O nome do arquivo ficou do tempo da exclusão definitiva; o comportamento testado aqui é o novo."""

import pytest
from fastapi import HTTPException

from rh_api.config import get_settings
from rh_api.repositories.security import SecurityRepositoryMixin
from rh_api.services import acesso_cache, sessao_unica

ADMIN = {"id_usuario": 1, "perfil": "administrador", "nome": "Adm", "email": "adm@example.com"}
TECNICO = {"id_usuario": 2, "perfil": "tecnico_senior", "nome": "Tec", "email": "tec@example.com"}


class _Cursor:
    def __init__(self, *, perfil="rh", status="Ativo", outros_admins=1, identidade=None, usuarios=None):
        self.perfil = perfil
        self.status = status
        self.outros_admins = outros_admins
        self.identidade = identidade
        self.usuarios = usuarios or []
        self.executions = []
        self._row = None
        self._rows = []

    def execute(self, sql, params=()):
        s = " ".join(str(sql).split())
        self.executions.append((s, tuple(params or ())))
        self._row, self._rows = None, []
        if "COUNT(*) FROM usuarios WHERE perfil_id" in s:
            self._row = (self.outros_admins,)
        elif s.startswith("SELECT TOP 1 id_usuario, nome, sobrenome, email, login, status"):
            self._row = self.identidade
        elif "FROM usuarios LEFT JOIN perfis" in s:
            self._rows = self.usuarios
        return self

    def fetchone(self):
        return self._row

    def fetchall(self):
        return self._rows


class _Conn:
    def __init__(self, cursor):
        self.c = cursor
        self.commits = 0

    def cursor(self):
        return self.c

    def commit(self):
        self.commits += 1

    def close(self):
        pass


class _Repo(SecurityRepositoryMixin):
    def __init__(self, cursor):
        self.conn = _Conn(cursor)
        self.settings = get_settings()

    def _connect(self):
        return self.conn

    def _get_system_user_by_id(self, cursor, id_usuario):
        return {"id_usuario": id_usuario, "perfil_id": cursor.perfil, "nome": "X", "email": "x@x.com", "status": cursor.status}

    def _insert_audit_log(self, cursor, **kwargs):
        cursor.audit = kwargs


@pytest.fixture(autouse=True)
def _limpar_caches():
    sessao_unica.definir_carregador(lambda: {})
    yield
    sessao_unica.definir_carregador(None)
    acesso_cache.definir_carregador(None)


def _sqls(cursor, inicio):
    return [s for s, _ in cursor.executions if s.startswith(inicio)]


# ---------------------------------------------------------------- exclusão lógica
def test_exclusao_e_logica_mantem_vinculos_e_encerra_a_sessao():
    sessao_unica.registrar(10, "sessao-aberta")
    cursor = _Cursor()
    repo = _Repo(cursor)
    assert repo.delete_system_user(10, actor=ADMIN, justificativa="Desligado da empresa") == {"success": True}
    assert not _sqls(cursor, "DELETE"), "nada é apagado: a linha e os vínculos ficam"
    update = next((s, p) for s, p in cursor.executions if s.startswith("UPDATE usuarios SET status = ?"))
    assert "excluido_em = GETDATE()" in update[0] and update[1][0] == "Excluido" and update[1][-1] == 10
    assert any("sessao_web_id" in s for s, _ in cursor.executions)
    assert cursor.audit["acao"] == "excluir_usuario" and cursor.audit["justificativa"] == "Desligado da empresa"
    assert cursor.audit["valor_novo"] == {"status": "Excluido"}
    assert repo.conn.commits == 1
    # o token da sessão que estava aberta deixa de valer neste processo na hora
    assert sessao_unica.conferir(10, "sessao-aberta") is not None


def test_historico_de_monitoria_nao_impede_mais_a_exclusao():
    cursor = _Cursor()
    _Repo(cursor).delete_system_user(10, actor=ADMIN, justificativa="Saiu")
    assert not any("monitorias" in s for s, _ in cursor.executions)


@pytest.mark.parametrize("motivo", ["", "   "])
def test_motivo_e_obrigatorio(motivo):
    repo = _Repo(_Cursor())
    with pytest.raises(HTTPException) as erro:
        repo.delete_system_user(10, actor=ADMIN, justificativa=motivo)
    assert erro.value.status_code == 400
    assert repo.conn.commits == 0


def test_nao_exclui_a_si_mesmo():
    repo = _Repo(_Cursor())
    with pytest.raises(HTTPException) as erro:
        repo.delete_system_user(1, actor=ADMIN, justificativa="x")
    assert erro.value.status_code == 409


def test_so_o_administrador_exclui_mesmo_com_a_permissao():
    repo = _Repo(_Cursor())
    with pytest.raises(HTTPException) as erro:
        repo.delete_system_user(10, actor=TECNICO, justificativa="x")
    assert erro.value.status_code == 403
    assert repo.conn.commits == 0


def test_bloqueia_ultimo_administrador_ativo():
    repo = _Repo(_Cursor(perfil="administrador", outros_admins=0))
    with pytest.raises(HTTPException, match="último administrador"):
        repo.delete_system_user(10, actor=ADMIN, justificativa="x")


def test_ja_excluido_nao_exclui_de_novo():
    repo = _Repo(_Cursor(status="Excluido"))
    with pytest.raises(HTTPException) as erro:
        repo.delete_system_user(10, actor=ADMIN, justificativa="x")
    assert erro.value.status_code == 409


def test_rotina_interna_sem_ator_exclui_com_o_motivo_dela():
    cursor = _Cursor()
    _Repo(cursor).delete_system_user(10, actor=None, justificativa="Sem acesso há 130 dias (política de inatividade).")
    assert cursor.audit["justificativa"].startswith("Sem acesso")


# ---------------------------------------------------------------- status: desativar, bloquear, reativar
@pytest.mark.parametrize("acao", ["desativar", "bloquear"])
def test_desativar_ou_bloquear_encerra_a_sessao(acao):
    sessao_unica.registrar(10, "sessao-aberta")
    cursor = _Cursor()
    _Repo(cursor).set_system_user_status(10, {"acao": acao, "justificativa": "x"}, actor=ADMIN)
    assert any("sessao_web_id" in s for s, _ in cursor.executions)
    assert sessao_unica.conferir(10, "sessao-aberta") is not None


def test_ativar_nao_mexe_na_sessao():
    cursor = _Cursor(status="Inativo")
    _Repo(cursor).set_system_user_status(10, {"acao": "ativar"}, actor=ADMIN)
    assert not any("sessao_web_id" in s for s, _ in cursor.executions)


def test_excluido_so_volta_pela_reativacao_do_administrador():
    with pytest.raises(HTTPException) as erro:
        _Repo(_Cursor(status="Excluido")).set_system_user_status(10, {"acao": "desativar"}, actor=ADMIN)
    assert erro.value.status_code == 409
    with pytest.raises(HTTPException) as erro:
        _Repo(_Cursor(status="Excluido")).set_system_user_status(10, {"acao": "ativar"}, actor=TECNICO)
    assert erro.value.status_code == 403
    cursor = _Cursor(status="Excluido")
    assert _Repo(cursor).set_system_user_status(10, {"acao": "ativar"}, actor=ADMIN) == {"success": True}
    assert cursor.audit["valor_novo"] == {"status": "Ativo"}


def test_edicao_nao_exclui_nem_mexe_em_excluido():
    with pytest.raises(HTTPException) as erro:
        _Repo(_Cursor(status="Excluido")).update_system_user(10, {"nome": "Y"}, actor=ADMIN)
    assert erro.value.status_code == 409
    with pytest.raises(HTTPException) as erro:
        _Repo(_Cursor()).update_system_user(10, {"status": "Excluido"}, actor=ADMIN)
    assert erro.value.status_code == 400


# ---------------------------------------------------------------- e-mail/login seguem ocupados
@pytest.mark.parametrize(("linha", "trecho"), [
    ((7, "Ana", "", "ana@example.com", "ana", "Excluido"), "excluído com este e-mail: reative-o em Configurações > Usuários"),
    ((7, "Ana", "", "outra@example.com", "ana", "Excluido"), "excluído com este login: reative-o"),
])
def test_email_ou_login_de_excluido_da_409_claro(linha, trecho):
    cursor = _Cursor(identidade=linha)
    with pytest.raises(HTTPException) as erro:
        SecurityRepositoryMixin._ensure_user_identity_available(cursor, email="ana@example.com", login="ana")
    assert erro.value.status_code == 409 and trecho in erro.value.detail


# ---------------------------------------------------------------- Configurações > Usuários
def _linha_usuario(id_usuario, status):
    return {"id_usuario": id_usuario, "login": f"u{id_usuario}", "nome": f"U{id_usuario}", "email": f"u{id_usuario}@example.com",
            "perfil_id": "operador", "status": status}


class _CursorLista(_Cursor):
    description = None

    def execute(self, sql, params=()):
        s = " ".join(str(sql).split())
        if "FROM usuarios" in s and "LEFT JOIN perfis" in s:
            self._rows = [tuple(r.values()) for r in self.usuarios]
            self.description = [(k,) for k in self.usuarios[0]]
        else:
            self._rows = []
        return self


def _ids(lista):
    return sorted(u["id_usuario"] for u in lista)


def test_lista_de_usuarios_esconde_excluido_por_padrao():
    usuarios = [_linha_usuario(1, "Ativo"), _linha_usuario(2, "Inativo"), _linha_usuario(3, "Excluido")]
    repo = _Repo(_CursorLista(usuarios=usuarios))
    assert _ids(repo.list_system_users()) == [1, 2]
    assert _ids(repo.list_system_users(status_usuario="excluido")) == [3]
    assert _ids(repo.list_system_users(status_usuario="todos")) == [1, 2, 3]
    assert _ids(repo.list_system_users(status_usuario="inativo")) == [2]

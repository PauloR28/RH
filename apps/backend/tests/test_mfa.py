"""MFA (TOTP): regras de acesso, token restrito, anti-replay, bloqueio, recuperação e ações do TI.

O repositório real roda sobre um SQLite em memória (anexado como `dbo`); dados sintéticos.
"""

from __future__ import annotations

import base64
import json
import logging
import sqlite3
import sys
import time
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from conecta.infrastructure.security.encryption import generate_encryption_key
from conecta.infrastructure.security.totp import generate_code
from fastapi import HTTPException
from fastapi.routing import APIRoute
from fastapi.security import HTTPAuthorizationCredentials
from fastapi.testclient import TestClient
from starlette.requests import Request

from rh_api import auth, dependencies
from rh_api.config import get_settings
from rh_api.passwords import hash_password
from rh_api.repositories import mfa as mfa_modulo
from rh_api.repositories import mfa_schema, security
from rh_api.repositories.mfa import MfaRepositoryMixin
from rh_api.services import mfa_politica, seguranca_config, sessao_unica

SENHA = "senha-sintetica-123"

sqlite3.register_converter("DATETIME", lambda b: datetime.fromisoformat(b.decode()))
sqlite3.register_adapter(datetime, lambda d: d.isoformat(sep=" "))


def _traduzir(sql: str) -> str:
    if "sp_executesql" in sql:  # encerramento de sessão (mecanismo já existente)
        return "UPDATE dbo.usuarios SET sessao_web_id = ? WHERE id_usuario = ?"
    return sql.replace("WITH (UPDLOCK, ROWLOCK)", "").replace("SELECT TOP 1", "SELECT")


class Cursor:
    def __init__(self, db, log):
        self._c = db.cursor()
        self._log = log

    def execute(self, sql, params=()):
        self._log.append(sql)
        traduzido = _traduzir(sql)
        if "FROM usuarios\n                LEFT JOIN perfis" in traduzido:
            traduzido = "SELECT *, perfil_id AS perfil_nome FROM dbo.usuarios WHERE login = ? OR email = ?"
        self._c.execute(traduzido, params)
        return self

    def fetchone(self):
        return self._c.fetchone()

    def fetchall(self):
        return self._c.fetchall()

    @property
    def description(self):
        return self._c.description

    @property
    def rowcount(self):
        return self._c.rowcount


class Banco:
    def __init__(self):
        self.db = sqlite3.connect(":memory:", detect_types=sqlite3.PARSE_DECLTYPES, check_same_thread=False)
        self.db.create_function("GETDATE", 0, lambda: datetime.now().isoformat(sep=" "))
        self.db.execute("ATTACH ':memory:' AS dbo")
        self.db.execute(
            "CREATE TABLE dbo.usuarios (id_usuario INTEGER PRIMARY KEY, login TEXT, nome TEXT, sobrenome TEXT, cargo TEXT,"
            " email TEXT, perfil_id TEXT, nivel TEXT, status TEXT, senha_hash TEXT, provedor_autenticacao TEXT,"
            " avatar_ilustrado TEXT, deve_trocar_senha INT, falhas_login INT, bloqueado_ate DATETIME,"
            " ultimo_acesso_em DATETIME, atualizado_em DATETIME, mfa_enabled INT, mfa_secret_encrypted TEXT,"
            " mfa_secret_pendente_encrypted TEXT, mfa_exigencia TEXT, mfa_ultimo_passo INT, mfa_falhas INT,"
            " mfa_bloqueado_ate DATETIME, mfa_redefinido_em DATETIME, sessao_web_id TEXT)"
        )
        self.db.execute(
            "CREATE TABLE dbo.usuarios_mfa_recuperacao (id INTEGER PRIMARY KEY, id_usuario INT, codigo_hash TEXT,"
            " usado_em DATETIME)"
        )
        self.sql: list[str] = []
        for id_usuario, login, perfil in ((1, "ti", "administrador"), (2, "sup", "supervisor"), (3, "op", "operador")):
            self.db.execute(
                "INSERT INTO dbo.usuarios (id_usuario, login, nome, email, perfil_id, status, senha_hash, deve_trocar_senha)"
                " VALUES (?, ?, ?, ?, ?, 'Ativo', ?, 0)",
                (id_usuario, login, login.upper(), f"{login}@exemplo.invalid", perfil, hash_password(SENHA)),
            )

    def cursor(self):
        return Cursor(self.db, self.sql)

    def commit(self):
        self.db.commit()

    def rollback(self):
        self.db.rollback()

    def close(self):
        pass

    def coluna(self, nome, id_usuario=2):
        return self.db.execute(f"SELECT {nome} FROM dbo.usuarios WHERE id_usuario = ?", (id_usuario,)).fetchone()[0]


class Repo(security.SecurityRepositoryMixin):
    def _get_system_user_by_id(self, cursor, id_usuario):
        cursor.execute("SELECT *, perfil_id AS perfil_nome FROM dbo.usuarios WHERE id_usuario = ?", (id_usuario,))
        return dict(zip([c[0] for c in cursor.description], cursor.fetchone(), strict=True))

    def __init__(self, banco, chave):
        self.banco = banco
        self.settings = SimpleNamespace(mfa_encryption_key=chave, mfa_issuer="Conecta", auth_token_ttl_minutes=480)
        self.logger = logging.getLogger("teste")
        self.auditoria: list[str] = []

    def _connect(self):
        return self.banco

    def _insert_audit_log(self, cursor, **kw):
        self.auditoria.append(kw.get("acao"))

    def record_audit_log(self, **kw):
        self.auditoria.append(kw.get("acao"))

    def _sa_estado(self, cursor, id_usuario):
        return {}

    def _sa_bloqueio(self, *a, **kw):
        return None

    def _sa_usar_provisoria(self, *a, **kw):
        return False

    def _sa_registrar_erro(self, *a, **kw):
        return None

    def _sa_temporaria_vencida(self, *a, **kw):
        return None

    def _sa_abrir_sessao(self, *a, **kw):
        return ""

    def _sa_dados_aviso(self, *a, **kw):
        return {}

    def _get_role_permissions_from_db(self, cursor, perfil):
        return ["usuarios.visualizar"]

    def _get_user_operacoes(self, cursor, id_usuario):
        return ["OP-SINTETICA"]

    def get_system_user_for_session(self, id_usuario):
        linha = self.banco.db.execute(
            "SELECT login, perfil_id, status FROM dbo.usuarios WHERE id_usuario = ?", (id_usuario,)
        ).fetchone()
        return {"id_usuario": id_usuario, "login": linha[0], "perfil": linha[1], "status": linha[2],
                "operacoes": ["OP-SINTETICA"]}

    def abrir_sessao_web(self, id_usuario, *, origem=""):
        return ""

    def wfm_presenca_automatica_login(self, user):
        return None


@pytest.fixture
def ambiente(monkeypatch):
    chave = generate_encryption_key()
    monkeypatch.setenv("RH_MFA_ENCRYPTION_KEY", chave)
    monkeypatch.setenv("RH_AUTH_TOKEN_SECRET", "segredo-de-teste-com-tamanho-suficiente-123")
    monkeypatch.setenv("RH_AUTH_PASSWORD", "")
    get_settings.cache_clear()
    monkeypatch.setattr(MfaRepositoryMixin, "_mfa_schema_pronto", True)
    monkeypatch.setattr(security, "usuario_sem_acesso", lambda cursor, linha: False)
    monkeypatch.setattr(security.notificacao_ti, "disparar", lambda *a, **kw: None)
    monkeypatch.setattr(mfa_modulo, "usuario_sem_acesso", lambda cursor, linha: False)
    monkeypatch.setattr(dependencies.acesso_cache, "status_sem_acesso", lambda id_usuario: False)
    seguranca_config.definir_carregador(lambda: {})
    banco = Banco()
    yield SimpleNamespace(banco=banco, repo=Repo(banco, chave), chave=chave)
    seguranca_config.definir_carregador(None)
    get_settings.cache_clear()


def _ativar(repo, id_usuario=2):
    dados = repo.begin_mfa_enrollment(id_usuario)
    codigos = repo.enable_mfa(id_usuario, generate_code(dados["secret"]))["codigos_recuperacao"]
    return dados["secret"], codigos


def _proximo(segredo):
    """Código do passo seguinte (dentro da janela), para não esbarrar no anti-replay."""
    return generate_code(segredo, timestamp=int(time.time()) + 30)


def _erro(funcao, *args, **kw) -> HTTPException:
    with pytest.raises(HTTPException) as capturado:
        funcao(*args, **kw)
    return capturado.value


def _cliente(repo):
    from rh_api.main import create_app

    app = create_app()
    app.dependency_overrides[dependencies.get_repository] = lambda: repo
    return app, TestClient(app, base_url="https://testserver")


def test_migration_v082_coincide_com_o_codigo():
    arquivo = Path(__file__).resolve().parents[3] / "infra" / "sql" / "migrations" / "V088__mfa.sql"
    assert arquivo.read_text(encoding="utf-8") == mfa_schema.render_migration_sql()


# ---------------------------------------------------------------- regra 1: quem é exigido
def test_padrao_exige_todos_menos_operador_e_vem_da_configuracao(ambiente):
    assert mfa_politica.exigido("supervisor", None) and mfa_politica.exigido("administrador", None)
    assert not mfa_politica.exigido("operador", None)
    assert mfa_politica.exigido("operador", "exigido") and not mfa_politica.exigido("supervisor", "dispensado")
    seguranca_config.definir_carregador(lambda: {"mfa_perfis_dispensados": ""})
    assert mfa_politica.exigido("operador", None)
    seguranca_config.definir_carregador(lambda: {"mfa_perfis_dispensados": "operador,supervisor"})
    assert not mfa_politica.exigido("supervisor", None)


def test_sessao_padrao_240_e_720_sem_sobrescrever_o_gravado(ambiente):
    assert seguranca_config.ler()["sessao_ociosa_minutos"] == 240
    assert seguranca_config.sessao_maxima_minutos(480) == 720
    seguranca_config.definir_carregador(lambda: {"sessao_maxima_minutos": "300", "sessao_ociosa_minutos": "60"})
    assert seguranca_config.sessao_maxima_minutos(480) == 300
    assert seguranca_config.ler()["sessao_ociosa_minutos"] == 60


# ---------------------------------------------------------------- regra 2: token restrito
def test_token_restrito_e_recusado_em_toda_rota_autenticada(ambiente):
    token, user = auth.create_session_for_user_record(
        {"id_usuario": 2, "login": "sup", "perfil": "administrador", "status": "Ativo", "mfa_pendente": True})
    assert user.mfa_pendente and not user.permissions
    assert auth.validate_access_token(token).mfa_pendente and not auth.validate_access_token(token).permissions
    carga = json.loads(base64.urlsafe_b64decode(token.split(".")[0] + "=="))
    assert carga["exp"] - time.time() <= auth.MFA_PENDENTE_MINUTOS * 60 + 5

    app, cliente = _cliente(ambiente.repo)

    def exige_usuario(dependente):
        return dependente.call is dependencies.get_current_user or any(map(exige_usuario, dependente.dependencies))

    cabecalho = {"Authorization": f"Bearer {token}"}
    conferidas = 0
    for rota in app.routes:
        if not isinstance(rota, APIRoute) or not exige_usuario(rota.dependant):
            continue
        caminho = rota.path
        for parametro in rota.param_convertors:
            caminho = caminho.replace("{" + parametro + "}", "1").replace("{" + parametro + ":path}", "1")
        for metodo in rota.methods:
            if (metodo, rota.path) in dependencies.ROTAS_MFA_PENDENTE:
                continue
            resposta = cliente.request(metodo, caminho, headers=cabecalho)
            assert resposta.status_code == 403, (metodo, rota.path, resposta.status_code)
            assert "MFA_CONFIGURACAO_OBRIGATORIA" in resposta.text, (metodo, rota.path)
            conferidas += 1
    assert conferidas > 200

    me = cliente.get("/auth/me", headers=cabecalho)
    assert me.status_code == 200 and me.json()["mfa_pendente"] and me.json()["permissoes"] == []


def test_login_sem_mfa_configurado_devolve_so_token_restrito_e_o_enable_libera(ambiente):
    _, cliente = _cliente(ambiente.repo)
    login = cliente.post("/auth/login", json={"usuario": "sup", "senha": SENHA}).json()
    assert login["mfa_pendente"] and login["permissoes"] == []
    cabecalho = {"Authorization": f"Bearer {login['access_token']}"}

    setup = cliente.post("/auth/mfa/setup", json={}, headers=cabecalho)
    assert setup.status_code == 200 and setup.headers["cache-control"] == "no-store"
    ativado = cliente.post("/auth/mfa/enable", json={"code": generate_code(setup.json()["secret"])}, headers=cabecalho)
    assert ativado.status_code == 200 and ativado.headers["cache-control"] == "no-store"
    corpo = ativado.json()
    assert len(corpo["codigos_recuperacao"]) == 8
    assert corpo["sessao"]["mfa_pendente"] is False and corpo["sessao"]["access_token"]
    # O restrito é revogado.
    assert cliente.get("/auth/me", headers=cabecalho).status_code == 401


def test_primeiro_acesso_mantem_a_troca_obrigatoria_de_senha(ambiente):
    ambiente.banco.db.execute("UPDATE dbo.usuarios SET deve_trocar_senha = 1 WHERE id_usuario = 2")
    _, cliente = _cliente(ambiente.repo)
    login = cliente.post("/auth/login", json={"usuario": "sup", "senha": SENHA}).json()
    cabecalho = {"Authorization": f"Bearer {login['access_token']}"}
    segredo = cliente.post("/auth/mfa/setup", json={}, headers=cabecalho).json()["secret"]
    corpo = cliente.post("/auth/mfa/enable", json={"code": generate_code(segredo)}, headers=cabecalho).json()
    assert corpo["sessao"]["deve_trocar_senha"] is True


def test_operador_entra_sem_mfa(ambiente):
    registro = ambiente.repo.authenticate_system_user("op", SENHA)
    assert not registro.get("mfa_pendente")


# ---------------------------------------------------------------- regra 3: senha, SSO e app por e-mail
def test_login_por_senha_pede_o_codigo_e_nao_cai_no_fallback(ambiente, monkeypatch):
    segredo, _ = _ativar(ambiente.repo)
    erro = _erro(auth.authenticate_session, "sup", SENHA, repository=ambiente.repo)
    assert erro.status_code == 401 and erro.detail.startswith("MFA_CODIGO_NECESSARIO")
    assert _erro(auth.authenticate_session, "sup", SENHA, repository=ambiente.repo, mfa_code="000000").status_code == 401
    # Mesmo com credenciais de ambiente iguais, a recusa do MFA não vira sessão.
    monkeypatch.setenv("RH_AUTH_USER", "sup")
    monkeypatch.setenv("RH_AUTH_PASSWORD", SENHA)
    get_settings.cache_clear()
    assert _erro(auth.authenticate_session, "sup", SENHA, repository=ambiente.repo).detail.startswith("MFA_")
    token, user = auth.authenticate_session("sup", SENHA, repository=ambiente.repo, mfa_code=_proximo(segredo))
    assert token and not user.mfa_pendente and user.id_usuario == 2


class _SessaoRequest:
    def __init__(self, sessao):
        self.session = sessao
        self.client = None
        self.headers = {}


def test_sso_nao_emite_sessao_antes_do_codigo(ambiente):
    from rh_api.routers import auth as rotas
    from rh_api.schemas.auth import MfaCodeRequest

    segredo, _ = _ativar(ambiente.repo)
    request = _SessaoRequest({rotas.MICROSOFT_USER_SESSION_KEY: 2})
    erro = _erro(rotas.complete_microsoft_login, request, ambiente.repo)
    assert erro.detail.startswith("MFA_CODIGO_NECESSARIO")
    assert _erro(rotas.complete_microsoft_mfa, MfaCodeRequest(code="000000"), request, ambiente.repo).status_code == 401
    resposta = rotas.complete_microsoft_mfa(MfaCodeRequest(code=_proximo(segredo)), request, ambiente.repo)
    assert resposta.access_token and not resposta.mfa_pendente
    assert rotas.MICROSOFT_MFA_SESSION_KEY not in request.session


def test_sso_de_quem_precisa_configurar_recebe_token_restrito(ambiente):
    from rh_api.routers import auth as rotas

    resposta = rotas.complete_microsoft_login(_SessaoRequest({rotas.MICROSOFT_USER_SESSION_KEY: 2}), ambiente.repo)
    assert resposta.mfa_pendente and resposta.permissoes == []


def test_login_do_app_so_por_email_recusa_exigido_ou_ativo(ambiente):
    ambiente.banco.db.execute("UPDATE dbo.usuarios SET perfil_id = 'funcionario' WHERE id_usuario = 3")
    original = Cursor.execute

    def execute(self, sql, params=()):
        if "LOWER(LTRIM(RTRIM(usuarios.email)))" in sql:
            self._c.execute("SELECT *, perfil_id AS perfil_nome FROM dbo.usuarios WHERE email = ?", params)
            return self
        return original(self, sql, params)

    Cursor.execute = execute
    try:
        erro = _erro(ambiente.repo.authenticate_app_email, "op@exemplo.invalid")
        assert erro.status_code == 403 and "duas etapas" in erro.detail
        ambiente.banco.db.execute("UPDATE dbo.usuarios SET mfa_exigencia = 'dispensado' WHERE id_usuario = 3")
        assert ambiente.repo.authenticate_app_email("op@exemplo.invalid")["id_usuario"] == 3
        ambiente.banco.db.execute("UPDATE dbo.usuarios SET mfa_enabled = 1 WHERE id_usuario = 3")
        assert _erro(ambiente.repo.authenticate_app_email, "op@exemplo.invalid").status_code == 403
    finally:
        Cursor.execute = original


# ---------------------------------------------------------------- regra 4: setup
def test_setup_nao_sobrescreve_segredo_ativo(ambiente):
    segredo, _ = _ativar(ambiente.repo)
    ativo = ambiente.banco.coluna("mfa_secret_encrypted")
    assert _erro(ambiente.repo.begin_mfa_enrollment, 2).status_code == 409
    assert _erro(ambiente.repo.begin_mfa_enrollment, 2, code="000000").status_code == 400
    novo = ambiente.repo.begin_mfa_enrollment(2, code=_proximo(segredo))
    assert ambiente.banco.coluna("mfa_secret_encrypted") == ativo  # só promove no enable
    assert ambiente.banco.coluna("mfa_secret_pendente_encrypted")
    ambiente.repo.enable_mfa(2, generate_code(novo["secret"]))
    assert ambiente.banco.coluna("mfa_secret_encrypted") != ativo
    assert ambiente.banco.coluna("mfa_secret_pendente_encrypted") is None


def test_token_restrito_nao_reconfigura_conta_ativa(ambiente):
    _ativar(ambiente.repo)
    assert _erro(ambiente.repo.enable_mfa, 2, "000000", somente_primeiro=True).status_code == 409


# ---------------------------------------------------------------- regra 5: recuperação
def test_codigos_de_recuperacao_uso_unico_so_hash_e_regeneracao(ambiente):
    segredo, codigos = _ativar(ambiente.repo)
    assert len(set(codigos)) == 8 and all(len(c.replace("-", "")) == 10 for c in codigos)
    guardados = [r[0] for r in ambiente.banco.db.execute("SELECT codigo_hash FROM dbo.usuarios_mfa_recuperacao")]
    assert len(guardados) == 8 and not set(guardados) & {c.replace("-", "") for c in codigos}
    ambiente.repo.verify_mfa_login(2, codigos[0].lower())
    assert "mfa_recuperacao_usada" in ambiente.repo.auditoria
    assert _erro(ambiente.repo.verify_mfa_login, 2, codigos[0]).status_code == 401
    assert ambiente.repo.mfa_situacao_usuario(2)["codigos_disponiveis"] == 7
    # Regenerar exige o código do aplicativo (recuperação não serve) e invalida os antigos.
    assert _erro(ambiente.repo.regenerate_recovery_codes, 2, codigos[1]).status_code == 400
    novos = ambiente.repo.regenerate_recovery_codes(2, _proximo(segredo))
    assert _erro(ambiente.repo.verify_mfa_login, 2, codigos[1]).status_code == 401
    ambiente.repo.verify_mfa_login(2, novos[0])


# ---------------------------------------------------------------- regra 6: replay e bloqueio
def test_mesmo_codigo_nao_vale_duas_vezes(ambiente):
    segredo, _ = _ativar(ambiente.repo)
    codigo = _proximo(segredo)
    ambiente.repo.verify_mfa_login(2, codigo)
    assert _erro(ambiente.repo.verify_mfa_login, 2, codigo).detail == mfa_politica.MSG_CODIGO_REPETIDO


def test_bloqueio_apos_5_falhas_persistido(ambiente):
    segredo, codigos = _ativar(ambiente.repo)
    status = [_erro(ambiente.repo.verify_mfa_login, 2, c).status_code
              for c in ("000000", "111111", "AAAAA-AAAAA", "222222", "BBBBB-BBBBB")]
    assert status == [401, 401, 401, 401, 429]
    assert ambiente.banco.coluna("mfa_bloqueado_ate") > datetime.now()
    assert "mfa_bloqueio" in ambiente.repo.auditoria
    outro = Repo(ambiente.banco, ambiente.chave)  # outro processo: o bloqueio está no banco
    for codigo in (_proximo(segredo), codigos[0]):
        assert _erro(outro.verify_mfa_login, 2, codigo).detail.startswith("MFA_BLOQUEADO")


# ---------------------------------------------------------------- regra 7: sem chave
def test_sem_chave_ninguem_novo_e_obrigado_mas_mfa_ativo_continua_negado(ambiente, caplog):
    segredo, codigos = _ativar(ambiente.repo)
    ambiente.repo.settings.mfa_encryption_key = ""
    for codigo in (generate_code(segredo), codigos[0]):
        assert _erro(ambiente.repo.authenticate_system_user, "sup", SENHA, mfa_code=codigo).status_code == 503
    assert not ambiente.repo.authenticate_system_user("ti", SENHA).get("mfa_pendente")
    assert _erro(ambiente.repo.begin_mfa_enrollment, 1).status_code == 503
    with caplog.at_level(logging.WARNING):
        mfa_politica.avisar_chave(ambiente.repo.settings)
    assert "RH_MFA_ENCRYPTION_KEY" in caplog.text


# ---------------------------------------------------------------- regra 8: TI
def test_ti_zera_e_dispensa_com_motivo_e_nunca_a_si_mesmo(ambiente):
    ti = {"id_usuario": 1, "perfil": "administrador"}
    _ativar(ambiente.repo)
    assert _erro(ambiente.repo.reset_user_mfa, 2, actor=ti, reason="oi").status_code == 422
    assert _erro(ambiente.repo.reset_user_mfa, 1, actor=ti, reason="perdeu o celular").status_code == 403
    assert _erro(ambiente.repo.set_user_mfa_requirement, 1, "dispensado", actor=ti, reason="motivo ok").status_code == 403
    assert _erro(ambiente.repo.set_user_mfa_requirement, 2, "dispensado", actor=ti).status_code == 422
    # Fronteira do Administrador preservada.
    tecnico = {"id_usuario": 9, "perfil": "supervisor"}
    assert _erro(ambiente.repo.reset_user_mfa, 1, actor=tecnico, reason="perdeu o celular").status_code == 403

    ambiente.repo.reset_user_mfa(2, actor=ti, reason="perdeu o celular")
    assert ambiente.repo.mfa_situacao_usuario(2)["estado"] == "pendente"
    assert not ambiente.banco.coluna("mfa_secret_encrypted")
    assert ambiente.banco.db.execute("SELECT COUNT(*) FROM dbo.usuarios_mfa_recuperacao").fetchone()[0] == 0

    _ativar(ambiente.repo)
    ambiente.repo.set_user_mfa_requirement(2, "dispensado", actor=ti, reason="sem celular")
    assert ambiente.repo.mfa_situacao_usuario(2)["estado"] == "dispensado"
    assert ambiente.repo.mfa_situacao_usuario(3)["estado"] == "nao_exigido"
    ambiente.repo.set_user_mfa_requirement(3, "exigido", actor=ti)
    assert ambiente.repo.authenticate_system_user("op", SENHA)["mfa_pendente"]
    assert {"mfa_ativar", "mfa_reset_administrativo", "mfa_dispensado", "mfa_exigido"} <= set(ambiente.repo.auditoria)


# ---------------------------------------------------------------- regras 9/10
def test_senha_nao_mexe_no_mfa_e_segredo_nao_vai_para_o_log(ambiente, caplog):
    fonte = Path(security.__file__).with_name("senha_acesso.py").read_text(encoding="utf-8")
    assert "mfa_enabled" not in fonte and "mfa_secret" not in fonte
    with caplog.at_level(logging.DEBUG):
        segredo, codigos = _ativar(ambiente.repo)
    assert segredo not in caplog.text and codigos[0] not in caplog.text and "otpauth" not in caplog.text


# ---------------------------------------------------------------- regra 12: QR code
def test_qr_code_svg_escalavel_e_sem_a_biblioteca_so_a_chave(monkeypatch):
    pytest.importorskip("segno")
    uri = "otpauth://totp/Conecta%3Apessoa?secret=JBSWY3DPEHPK3PXP&issuer=Conecta"
    svg = mfa_politica.qr_svg(uri)
    assert "<svg" in svg and "viewBox=" in svg and "otpauth" not in svg
    monkeypatch.setitem(sys.modules, "segno", None)
    assert mfa_politica.qr_svg(uri) == ""


# ---------------------------------------------------------------- correções da revisão independente
def _pedido(caminho, *, metodo="GET", host="testserver", raiz=""):
    return Request({"type": "http", "method": metodo, "path": caminho, "root_path": raiz, "query_string": b"",
                    "scheme": "https", "server": ("testserver", 443), "headers": [(b"host", host.encode())]})


def test_token_restrito_nao_passa_com_host_forjado(ambiente):
    token, _ = auth.create_session_for_user_record(
        {"id_usuario": 2, "login": "sup", "perfil": "supervisor", "status": "Ativo", "mfa_pendente": True})
    credencial = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)
    for host in ("testserver/auth/me?x=", "testserver/auth/me#"):
        assert _erro(dependencies.get_current_user, credencial, _pedido("/settings/users", host=host)).status_code == 403

    class Forjado:  # Starlette antigo: url.path segue o Host; vale o caminho do escopo
        method = "GET"
        url = SimpleNamespace(path="/auth/me")
        scope = {"path": "/settings/users"}
        headers: dict = {}

    assert _erro(dependencies.get_current_user, credencial, Forjado()).status_code == 403
    assert dependencies.get_current_user(credencial, _pedido("/api/auth/me", raiz="/api")).mfa_pendente
    _, cliente = _cliente(ambiente.repo)
    resposta = cliente.get("/api/status", headers={"Authorization": f"Bearer {token}", "Host": "testserver/auth/me?x="})
    assert resposta.status_code in (400, 403)


def test_so_administrador_altera_os_perfis_dispensados(ambiente):
    from rh_api.routers import settings as rotas

    gravadas: dict = {}

    class Gravador:
        def execute(self, sql, params=()):
            gravadas[params[0]] = params[1]

    repo = SimpleNamespace(_connect=lambda: SimpleNamespace(cursor=Gravador, commit=lambda: None, close=lambda: None))
    pedido = {"mfa_perfis_dispensados": ["operador", "supervisor"], "sessao_ociosa_minutos": 100}
    rotas.put_seguranca(pedido, user=auth.AuthenticatedUser(username="g", perfil="gestor"), repository=repo)
    assert "seguranca.mfa_perfis_dispensados" not in gravadas
    assert gravadas["seguranca.sessao_ociosa_minutos"] == "100"
    rotas.put_seguranca(pedido, user=auth.AuthenticatedUser(username="a", perfil="administrador"), repository=repo)
    assert gravadas["seguranca.mfa_perfis_dispensados"] == "operador,supervisor"


@pytest.mark.parametrize("acao", ["zerar", "exigir", "voltar_ao_padrao"])
def test_zerar_e_exigir_encerram_a_sessao_aberta(ambiente, acao):
    sessao_unica.definir_carregador(lambda: {})
    try:
        ti = {"id_usuario": 1, "perfil": "administrador"}
        token, _ = auth.create_session_for_user_record(
            {"id_usuario": 2, "login": "sup", "perfil": "supervisor", "status": "Ativo", "sessao_web_id": "aberta"})
        _, cliente = _cliente(ambiente.repo)
        cabecalho = {"Authorization": f"Bearer {token}"}
        assert cliente.get("/auth/me", headers=cabecalho).status_code == 200
        if acao == "zerar":
            ambiente.repo.reset_user_mfa(2, actor=ti, reason="perdeu o celular")
        elif acao == "exigir":
            ambiente.repo.set_user_mfa_requirement(2, "exigido", actor=ti)
        else:
            ambiente.banco.db.execute("UPDATE dbo.usuarios SET mfa_exigencia = 'dispensado' WHERE id_usuario = 2")
            ambiente.repo.set_user_mfa_requirement(2, "padrao", actor=ti)
        assert cliente.get("/auth/me", headers=cabecalho).status_code == 401
        assert ambiente.banco.coluna("sessao_web_id").startswith(sessao_unica.PREFIXO_ENCERRADA)
    finally:
        sessao_unica.definir_carregador(None)


def test_leitura_do_mfa_pelo_ti_respeita_a_fronteira_do_administrador(ambiente):
    _, cliente = _cliente(ambiente.repo)
    token, _ = auth.create_session_for_user_record(
        {"id_usuario": 9, "login": "tec", "perfil": "supervisor", "status": "Ativo",
         "permissoes": ["usuarios.redefinir_senha"]})
    assert _erro(ambiente.repo.mfa_situacao_para_ti, 1, actor=auth.validate_access_token(token)).status_code == 403
    assert ambiente.repo.mfa_situacao_para_ti(2, actor=auth.validate_access_token(token))["estado"] == "pendente"
    assert ambiente.repo.mfa_situacao_para_ti(1, actor={"id_usuario": 1, "perfil": "administrador"})["exigido"]
    rota = next(r for r in cliente.app.routes if getattr(r, "path", "") == "/settings/users/{id_usuario}/mfa")
    assert "mfa_situacao_para_ti" in rota.endpoint.__code__.co_names


def test_meu_mfa_aparece_para_todos_sem_liberar_a_senha(ambiente):
    fonte = (Path(__file__).resolve().parents[2] / "frontend" / "fonte" / "features" / "configuracoes"
             / "index.js").read_text(encoding="utf-8")
    abas = fonte[fonte.index("const ABAS_AMBIENTE"):fonte.index("const renderAmbiente")]
    assert "ambiente.seguranca') ?" not in abas and "id: 'seguranca'" in abas
    painel = fonte[fonte.index("${abaAmbiente === 'seguranca'"):fonte.index("${abaAmbiente === 'aparencia'")]
    antes, depois = painel.split("${controlador.possuiPermissao('ambiente.seguranca') ? html`")
    assert "MeuMfa" in antes and "Alterar senha" not in antes
    assert "Alterar senha" in depois and "Forma de login" in depois


def test_primeiro_cadastro_conta_como_login(ambiente, monkeypatch):
    from rh_api.repositories import mfa

    avisos, presencas = [], []
    monkeypatch.setattr(mfa.notificacao_ti, "disparar", lambda repo, cursor, evento, dados: avisos.append(evento))
    ambiente.repo.wfm_presenca_automatica_login = lambda user: presencas.append(user.id_usuario)
    _, cliente = _cliente(ambiente.repo)
    login = cliente.post("/auth/login", json={"usuario": "sup", "senha": SENHA}).json()
    assert ambiente.banco.coluna("ultimo_acesso_em") is None and "login" not in ambiente.repo.auditoria
    cabecalho = {"Authorization": f"Bearer {login['access_token']}"}
    segredo = cliente.post("/auth/mfa/setup", json={}, headers=cabecalho).json()["secret"]
    assert cliente.post("/auth/mfa/enable", json={"code": generate_code(segredo)}, headers=cabecalho).status_code == 200
    assert ambiente.banco.coluna("ultimo_acesso_em") is not None
    assert ambiente.repo.auditoria.count("login") == 1 and avisos == ["login"] and presencas == [2]

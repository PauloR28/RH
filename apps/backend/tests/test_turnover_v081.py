"""Registrar Turnover (V081, 06/dez/2026): desligamento irreversível do operador. Sem banco: cursor roteirizado."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi import HTTPException

from rh_api.auth import AuthenticatedUser
from rh_api.rbac import (
    PERMISSION_DEFINITIONS,
    ROLE_ADMIN,
    ROLE_MANAGER,
    ROLE_OPERATOR,
    ROLE_SUPERVISOR,
    get_role_permissions,
)
from rh_api.repositories import usuarios_desligamento as ud
from rh_api.repositories.security import SecurityRepositoryMixin
from rh_api.repositories.wfm import WfmRepositoryMixin
from rh_api.repositories.wfm_escala import WfmEscalaRepositoryMixin
from rh_api.repositories.wfm_gestao import WfmGestaoRepositoryMixin
from rh_api.repositories.wfm_presenca_status import WfmPresencaStatusRepositoryMixin
from rh_api.repositories.wfm_turnover import WfmTurnoverRepositoryMixin
from rh_api.services import wfm_presenca_status as ps

CHAVE = "wfm.turnover.registrar"
MIGRATIONS = Path(__file__).resolve().parents[3] / "infra" / "sql" / "migrations"
HOJE = date.today()


def _user(perfil, extra=(), sem=()):
    permissoes = (set(get_role_permissions(perfil)) | set(extra)) - set(sem)
    return AuthenticatedUser(username=f"u_{perfil}", id_usuario=77, nome="Chefe ZZTESTE", perfil=perfil, operacoes=frozenset({"OPA"}),
                             permissions=frozenset(permissoes))


# ---------------------------------------------------------------- banco falso
class _Cursor:
    def __init__(self, repo):
        self.repo, self.row, self.rows = repo, None, []
        self.connection = self

    def commit(self):
        pass

    def execute(self, sql, params=()):
        r = self.repo
        r.sqls.append((sql, tuple(params)))
        self.row, self.rows = None, []
        if sql.startswith("SELECT OBJECT_ID('dbo.usuarios_desligamento'"):
            self.row = (1,)
        elif sql.startswith("SELECT data_desligamento, registrado_por, aplicado_em FROM dbo.usuarios_desligamento"):
            self.row = r.evento
        elif sql.startswith("SELECT id_usuario, data_desligamento FROM dbo.usuarios_desligamento"):
            self.rows = [(r.id_operador, r.evento[0])] if r.evento and r.evento[0] <= params[1] else []  # honra o `ate` do SQL
        elif sql.startswith("SELECT TOP 1 1 FROM dbo.usuarios_desligamento"):
            self.row = (1,) if r.vencido else None
        elif sql.startswith("SELECT id_presenca, status, observacao FROM dbo.wfm_presencas"):
            self.row = r.presenca_atual

    def fetchone(self):
        return self.row

    def fetchall(self):
        return list(self.rows)


class _Conn:
    def __init__(self, repo):
        self.repo = repo

    def cursor(self):
        return _Cursor(self.repo)

    def commit(self):
        self.repo.commits += 1

    def rollback(self):
        pass

    def close(self):
        pass


class RepoFalso(WfmTurnoverRepositoryMixin, WfmEscalaRepositoryMixin, WfmPresencaStatusRepositoryMixin, WfmRepositoryMixin):
    id_operador = 5
    nome_operador = "José Antônio da Silva"

    def __init__(self, evento=None, vencido=False, presenca_atual=None, pode_editar=True):
        self.evento, self.vencido, self.presenca_atual, self.pode_editar = evento, vencido, presenca_atual, pode_editar
        self.sqls: list = []
        self.commits = 0
        self.auditorias: list = []
        self.status_chamadas: list = []

    def _connect(self):
        return _Conn(self)

    def _wfm_exigir_operacao(self, cursor, user, operacao, **_kw):
        return operacao

    def _wfm_operador_da_operacao(self, cursor, operacao, id_operador, **_kw):
        return {"id_usuario": id_operador, "nome": self.nome_operador}

    def _wfm_exigir_edicao_do_operador(self, cursor, user, operacao, id_operador):
        if not self.pode_editar:
            raise HTTPException(status_code=403, detail="Você não pode alterar este operador (fora da sua equipe/escopo ou conflito de interesse).")

    def wfm_audit(self, cursor, user, **kw):
        self.auditorias.append(("wfm", kw))

    def _insert_audit_log(self, cursor, **kw):
        self.auditorias.append(("geral", kw))

    def set_system_user_status(self, id_usuario, data, *, actor=None):
        self.status_chamadas.append((id_usuario, data["acao"]))
        return {"success": True}

    def _ops(self, prefixo):
        return [s for s in self.sqls if s[0].startswith(prefixo)]


def _registrar(repo, *, data, nome="jose antonio da silva", user=None, operacao="OPA"):
    return repo.wfm_registrar_turnover(user or _user(ROLE_SUPERVISOR), operacao, repo.id_operador, data, nome, "ZZTESTE")


# ---------------------------------------------------------------- permissão / rota
def test_permissao_nova_catalogo_e_perfis():
    assert CHAVE in PERMISSION_DEFINITIONS and PERMISSION_DEFINITIONS[CHAVE].critical
    assert CHAVE in get_role_permissions(ROLE_SUPERVISOR)
    assert CHAVE in get_role_permissions(ROLE_MANAGER)
    assert CHAVE in get_role_permissions(ROLE_ADMIN)
    assert CHAVE not in get_role_permissions(ROLE_OPERATOR)


def test_rota_post_turnover_exige_a_chave():
    from rh_api.routers.wfm import router

    rota = next(r for r in router.routes if r.path == "/wfm/turnover" and "POST" in r.methods)
    nomes = " ".join(str(d.call) for d in rota.dependant.dependencies)
    assert "require_permissions" in nomes or rota.dependencies  # dependência de permissão declarada na rota


def test_operador_nunca_registra():
    repo = RepoFalso()
    with pytest.raises(HTTPException) as erro:
        _registrar(repo, data=(HOJE).isoformat(), user=_user(ROLE_OPERATOR))
    assert erro.value.status_code == 403
    assert not repo._ops("INSERT INTO dbo.usuarios_desligamento")


def test_fora_do_escopo_da_equipe_e_recusado():
    repo = RepoFalso(pode_editar=False)
    with pytest.raises(HTTPException) as erro:
        _registrar(repo, data=HOJE.isoformat())
    assert erro.value.status_code == 403
    assert not repo._ops("INSERT INTO dbo.usuarios_desligamento") and repo.commits == 0


# ---------------------------------------------------------------- confirmação pelo nome (no backend)
@pytest.mark.parametrize("digitado", ["José Antônio da Silva", "jose antonio da silva", "  JOSE   ANTONIO DA SILVA ", "José Antonio da Silva"])
def test_nome_confere_sem_caixa_nem_acento(digitado):
    assert ud.nome_confere(digitado, "José Antônio da Silva")


@pytest.mark.parametrize("digitado", ["", "José", "Outra Pessoa", "jose antonio da silva junior"])
def test_nome_diferente_nao_confere_e_nada_e_gravado(digitado):
    repo = RepoFalso()
    with pytest.raises(HTTPException) as erro:
        _registrar(repo, data=HOJE.isoformat(), nome=digitado)
    assert erro.value.status_code == 400
    assert not repo._ops("INSERT") and not repo._ops("UPDATE") and repo.commits == 0 and not repo.status_chamadas


# ---------------------------------------------------------------- X passada x futura
def test_x_de_hoje_grava_evento_lanca_to_audita_e_desativa_na_hora():
    repo = RepoFalso()
    r = _registrar(repo, data=HOJE.isoformat())
    assert r == {"success": True, "data": HOJE.isoformat(), "desativado": True, "agendado": False}
    evento = repo._ops("INSERT INTO dbo.usuarios_desligamento")
    assert len(evento) == 1 and evento[0][1][:3] == (5, "OPA", HOJE) and evento[0][1][4] == "u_supervisor"  # confirmou: o ator, não o nome do operador
    presenca = repo._ops("INSERT INTO dbo.wfm_presencas")
    assert presenca and presenca[0][1][:4] == ("OPA", 5, HOJE, ps.TURNOVER) and presenca[0][1][5] == "Chefe ZZTESTE"
    assert repo.status_chamadas == [(5, "desativar")]  # caminho oficial: encerra a sessão
    assert repo._ops("UPDATE dbo.usuarios_desligamento SET aplicado_em")  # marcado como aplicado
    tipos = {t for t, _ in repo.auditorias}
    assert tipos == {"wfm", "geral"}
    wfm = next(k for t, k in repo.auditorias if t == "wfm")
    assert wfm["acao"] == "registrar_turnover" and wfm["depois"]["data_desligamento"] == HOJE.isoformat()
    assert wfm["depois"]["confirmado_por"] == "u_supervisor" and "confirmacao_digitada" not in wfm["depois"]


def test_x_no_passado_sobrescreve_o_lancamento_do_dia_e_desativa():
    ontem = HOJE - timedelta(days=3)
    repo = RepoFalso(presenca_atual=(9, "PRESENTE", ""))
    r = _registrar(repo, data=ontem.isoformat())
    assert r["desativado"] is True
    assert repo._ops("UPDATE dbo.wfm_presencas")[0][1][0] == ps.TURNOVER
    wfm = next(k for t, k in repo.auditorias if t == "wfm")
    assert wfm["antes"]["status"] == "PRESENTE"


def test_x_futura_fica_pendente_e_nao_desativa_agora():
    futuro = HOJE + timedelta(days=10)
    repo = RepoFalso()
    r = _registrar(repo, data=futuro.isoformat())
    assert r == {"success": True, "data": futuro.isoformat(), "desativado": False, "agendado": True}
    assert repo.status_chamadas == []  # o acesso só cai em X
    assert not repo._ops("UPDATE dbo.usuarios_desligamento SET aplicado_em")  # aplicado_em segue NULL (a coluna nem é gravada)
    assert repo._ops("INSERT INTO dbo.usuarios_desligamento")


def test_data_muito_distante_e_invalida():
    with pytest.raises(HTTPException) as erro:
        _registrar(RepoFalso(), data=(HOJE + timedelta(days=900)).isoformat())
    assert erro.value.status_code == 400
    with pytest.raises(HTTPException):
        _registrar(RepoFalso(), data="31/12/2026")


def test_segundo_registro_do_mesmo_operador_e_409():
    repo = RepoFalso(evento=(HOJE, "alguem", None))
    with pytest.raises(HTTPException) as erro:
        _registrar(repo, data=HOJE.isoformat())
    assert erro.value.status_code == 409
    assert not repo._ops("INSERT INTO dbo.usuarios_desligamento")


# ---------------------------------------------------------------- irreversível
class _SecFalso(SecurityRepositoryMixin):
    def __init__(self, evento):
        self.evento, self.sqls, self.commits = evento, [], 0

    def _connect(self):
        return _Conn(self)

    def _get_system_user_by_id(self, cursor, id_usuario):
        return {"id_usuario": id_usuario}

    def _serialize_system_user(self, row, *a, **k):
        return {"perfil": "operador", "status": "Inativo"}

    def _insert_audit_log(self, *a, **k):
        pass


@pytest.mark.parametrize("acao", ["ativar", "desbloquear"])
def test_reativar_quem_foi_desligado_e_409(acao):
    repo = _SecFalso((HOJE, "x", None))
    with pytest.raises(HTTPException) as erro:
        repo.set_system_user_status(5, {"acao": acao}, actor=_user(ROLE_ADMIN))
    assert erro.value.status_code == 409 and "Desligado por Turnover" in erro.value.detail
    assert not [s for s in repo.sqls if s[0].lstrip().startswith("UPDATE")]


@pytest.mark.parametrize("acao", ["desativar", "bloquear"])
def test_desativar_ou_bloquear_continua_permitido(acao):
    repo = _SecFalso((HOJE, "x", None))
    repo._encerrar_sessao_usuario = staticmethod(lambda cursor, i: "")  # type: ignore[assignment]
    repo._depois_de_mudar_status = staticmethod(lambda i, s: None)  # type: ignore[assignment]
    assert repo.set_system_user_status(5, {"acao": acao}, actor=_user(ROLE_ADMIN)) == {"success": True}


def test_sem_desligamento_a_reativacao_segue_como_antes():
    repo = _SecFalso(None)
    repo._encerrar_sessao_usuario = staticmethod(lambda cursor, i: "")  # type: ignore[assignment]
    repo._depois_de_mudar_status = staticmethod(lambda i, s: None)  # type: ignore[assignment]
    assert repo.set_system_user_status(5, {"acao": "ativar"}, actor=_user(ROLE_ADMIN)) == {"success": True}


def test_lancamento_manual_que_readmite_e_recusado_a_partir_de_x():
    x = HOJE - timedelta(days=2)
    repo = RepoFalso(evento=(x, "alguem", None))
    with pytest.raises(HTTPException) as erro:
        repo.wfm_lancar_presenca(_user(ROLE_SUPERVISOR), "OPA", 5, HOJE.isoformat(), "PRESENTE")
    assert erro.value.status_code == 409
    # antes de X o lançamento segue livre; TO em X também
    repo2 = RepoFalso(evento=(x, "alguem", None))
    repo2._wfm_exigir_status_presenca = lambda *a, **k: None
    assert repo2.wfm_lancar_presenca(_user(ROLE_SUPERVISOR), "OPA", 5, (x - timedelta(days=1)).isoformat(), "PRESENTE") == {"success": True}
    assert repo2.wfm_lancar_presenca(_user(ROLE_SUPERVISOR), "OPA", 5, x.isoformat(), "TURNOVER") == {"success": True}


# ---------------------------------------------------------------- herdado / Diário (fora do cálculo a partir de X)
D = date(2026, 12, 10)


def _dias(a, b):
    return [a + timedelta(days=i) for i in range((b - a).days + 1)]


def test_herdado_com_evento_vale_de_x_em_diante_e_antes_de_x_nao_muda():
    linhas = [(5, D, "TURNOVER", True)]
    herdado = ps.dias_turnover_herdado(linhas, D - timedelta(days=5), D + timedelta(days=5), {5: D})
    assert {d for _i, d in herdado} == set(_dias(D + timedelta(days=1), D + timedelta(days=5)))  # X em si é o TO explícito
    assert all(d > D for _i, d in herdado)  # antes de X nada muda


def test_readmissao_manual_e_ignorada_so_com_evento():
    linhas = [(5, D, "TURNOVER", True), (5, D + timedelta(days=2), "PRESENTE", True)]
    fim = D + timedelta(days=5)
    com_evento = ps.dias_turnover_herdado(linhas, D, fim, {5: D})
    sem_evento = ps.dias_turnover_herdado(linhas, D, fim)  # TO manual comum (reversível, regra antiga preservada)
    assert (5, D + timedelta(days=3)) in com_evento and (5, D + timedelta(days=2)) in com_evento
    assert (5, D + timedelta(days=3)) not in sem_evento
    # lançamento manual ANTES de X continua valendo normalmente
    antes = [(5, D - timedelta(days=1), "PRESENTE", True), (5, D, "TURNOVER", True)]
    assert ps.dias_turnover_herdado(antes, D - timedelta(days=1), fim, {5: D}) == {(5, d) for d in _dias(D + timedelta(days=1), fim)}


def test_evento_sem_lancamento_de_to_ainda_vale_em_x():
    assert ps.dias_turnover_herdado([], D, D + timedelta(days=2), {5: D}) == {(5, D + timedelta(days=1)), (5, D + timedelta(days=2))}


def test_leitura_do_herdado_no_repositorio_inclui_o_evento_e_o_diario_usa_o_mesmo_caminho():
    class Cur:
        connection = None

        def __init__(self):
            self.row, self.rows = None, []

        def execute(self, sql, params=()):
            self.row, self.rows = None, []
            if sql.startswith("SELECT OBJECT_ID"):
                self.row = (1,)
            elif sql.startswith("SELECT id_usuario, data_desligamento FROM dbo.usuarios_desligamento"):
                self.rows = [(5, D)]
            elif sql.startswith("SELECT id_operador, MAX(CASE"):
                self.rows = []  # nenhum TO lançado em wfm_presencas (apagado): o evento basta
            elif sql.startswith("SELECT id_operador, data, status, lancado_por"):
                self.rows = [(5, D + timedelta(days=1), "PRESENTE", "Chefe")]  # readmissão manual legada: ignorada

        def fetchone(self):
            return self.row

        def fetchall(self):
            return list(self.rows)

    class R(WfmPresencaStatusRepositoryMixin):
        pass

    herdado = R()._wfm_turnover_herdado(Cur(), "OPA", D - timedelta(days=2), D + timedelta(days=2), [5])
    assert herdado == {(5, D + timedelta(days=1)), (5, D + timedelta(days=2))}
    # diario.py lê este mesmo método (hasattr(self, "_wfm_turnover_herdado")) e já descarta o operador do ABS/efetivo do dia
    fonte = (Path(__file__).resolve().parents[1] / "rh_api" / "repositories" / "diario.py").read_text(encoding="utf-8")
    assert "_wfm_turnover_herdado(cursor, operacao, data, data)" in fonte


# ---------------------------------------------------------------- duplicar escala / meses seguintes
def test_duplicar_mes_nao_inclui_quem_tem_x_antes_do_mes_de_destino():
    class Cur:
        connection = None

        def __init__(self, evento):
            self.evento, self.row, self.rows = evento, None, []

        def execute(self, sql, params=()):
            self.row, self.rows = None, []
            if sql.startswith("SELECT id_operador, data, id_turno"):
                self.rows = [(i, date(2026, 12, d), 10, None, None, 0) for i in (1, 2) for d in range(1, 32)]
            elif sql.startswith("SELECT OBJECT_ID"):
                self.row = (1,)
            elif sql.startswith("SELECT id_usuario, data_desligamento FROM dbo.usuarios_desligamento"):
                self.rows = [(2, self.evento)] if self.evento <= params[1] else []
            elif sql.startswith("SELECT id_turno FROM dbo.wfm_turnos"):
                self.rows = [(10,)]

        def fetchone(self):
            return self.row

        def fetchall(self):
            return list(self.rows)

    class R(WfmGestaoRepositoryMixin):
        def _wfm_pausas_do_mes(self, *a, **k):
            return {}

        def _wfm_todos_operadores(self, *a, **k):
            return [{"id_usuario": 1}, {"id_usuario": 2}]

    u = _user(ROLE_ADMIN)
    # X em dezembro: janeiro ainda inclui (os dias após X ficam fora do cálculo); X em dezembro < 1/jan => excluído
    plano = R()._wfm_plano_duplicar_mes(Cur(date(2026, 12, 20)), u, "OPA", "2026-12", "2027-01")
    assert {c[0]["id_operador"] for c in plano["copias"]} == {1}
    plano = R()._wfm_plano_duplicar_mes(Cur(date(2027, 1, 15)), u, "OPA", "2026-12", "2027-01")
    assert {c[0]["id_operador"] for c in plano["copias"]} == {1, 2}  # X dentro do mês de destino: ainda entra nesse mês


# ---------------------------------------------------------------- login barrado / lazy
class _CurLogin:
    def __init__(self, vencido, tabela=True):
        self.vencido, self.tabela, self.sqls, self.row = vencido, tabela, [], None
        self.connection = self

    def commit(self):
        pass

    def execute(self, sql, params=()):
        self.sqls.append(sql)
        self.row = None
        if sql.startswith("SELECT OBJECT_ID"):
            self.row = (1,) if self.tabela else (None,)
        elif sql.startswith("SELECT TOP 1 1 FROM dbo.usuarios_desligamento"):
            self.row = (1,) if self.vencido else None

    def fetchone(self):
        return self.row


def test_login_barra_desligamento_vencido_mesmo_sem_o_lazy():
    assert ud.usuario_sem_acesso(_CurLogin(vencido=True), {"id_usuario": 5, "status": "Ativo"}) is True
    assert ud.usuario_sem_acesso(_CurLogin(vencido=False), {"id_usuario": 5, "status": "Ativo"}) is False
    assert ud.usuario_sem_acesso(_CurLogin(vencido=False), {"id_usuario": 5, "status": "Inativo"}) is True  # comportamento antigo
    assert ud.usuario_sem_acesso(_CurLogin(vencido=True, tabela=False), {"id_usuario": 5, "status": "Ativo"}) is False  # V081 ausente


def test_lazy_aplica_vencidos_e_marca_aplicado():
    cur = _CurLogin(vencido=True)
    ud.aplicar_vencidos(cur)
    comandos = [s for s in cur.sqls if s.startswith("UPDATE")]
    assert len(comandos) == 2
    assert "SET status = 'Inativo'" in comandos[0] and "aplicado_em IS NULL" in comandos[0] and "<= CAST(GETDATE() AS DATE)" in comandos[0]
    assert "SET aplicado_em = GETDATE()" in comandos[1]
    assert not [s for s in _CurLogin(vencido=True, tabela=False).sqls if s.startswith("UPDATE")]
    sem_tabela = _CurLogin(vencido=True, tabela=False)
    ud.aplicar_vencidos(sem_tabela)
    assert not [s for s in sem_tabela.sqls if s.startswith("UPDATE")]


def test_cache_de_acessos_tambem_trata_vencido_como_sem_acesso():
    fonte = (Path(__file__).resolve().parents[1] / "rh_api" / "services" / "acesso_cache.py").read_text(encoding="utf-8")
    assert "aplicar_vencidos(cursor)" in fonte and "usuarios_desligamento WHERE data_desligamento <= CAST(GETDATE() AS DATE)" in fonte
    sec = (Path(__file__).resolve().parents[1] / "rh_api" / "repositories" / "security.py").read_text(encoding="utf-8")
    assert sec.count("usuario_sem_acesso(cursor, user_row)") == 4  # login, app, Microsoft e sessão


# ---------------------------------------------------------------- migration
def test_migration_v081_coincide_com_o_codigo_e_e_aditiva():
    sql = (MIGRATIONS / "V081__usuarios_desligamento.sql").read_text(encoding="utf-8").replace("\r\n", "\n")
    assert sql == ud.render_migration_sql()
    rollback = (MIGRATIONS / "V081__usuarios_desligamento.rollback.sql").read_text(encoding="utf-8").replace("\r\n", "\n")
    assert rollback == ud.render_rollback_sql()
    assert "OBJECT_ID('dbo.usuarios_desligamento', 'U') IS NULL" in sql  # idempotente
    assert "UNIQUE (id_usuario)" in sql and "data_desligamento DATE NOT NULL" in sql
    for coluna in ("operacao_base", "registrado_por", "registrado_em", "confirmado_por", "motivo NVARCHAR(300) NULL", "aplicado_em DATETIME NULL"):
        assert coluna in sql
    assert "DROP TABLE dbo.usuarios_desligamento" in rollback and "wfm.turnover.registrar" in rollback
    assert "UPDATE dbo.usuarios" not in sql and "DELETE" not in sql  # nenhum dado existente é alterado
    assert "wfm.turnover.registrar" in sql


def test_bootstrap_garante_a_tabela():
    fonte = (Path(__file__).resolve().parents[1] / "rh_api" / "repositories" / "bootstrap.py").read_text(encoding="utf-8")
    assert "ensure_usuarios_desligamento_schema(cursor)" in fonte


# ---------------------------------------------------------------- limites e proteções (decisão do Paulo, 06/dez/2026)
def test_passado_ate_30_dias_ok_e_alem_disso_400():
    assert _registrar(RepoFalso(), data=(HOJE - timedelta(days=30)).isoformat())["success"]
    repo = RepoFalso()
    with pytest.raises(HTTPException) as erro:
        _registrar(repo, data=(HOJE - timedelta(days=31)).isoformat())
    assert erro.value.status_code == 400 and "30 dias" in erro.value.detail
    assert not repo.sqls and repo.commits == 0
    assert _registrar(RepoFalso(), data=(HOJE + timedelta(days=366)).isoformat())["agendado"]  # futuro até 366 dias segue valendo


def test_proprio_turnover_e_403_antes_de_qualquer_consulta():
    repo = RepoFalso()
    with pytest.raises(HTTPException) as erro:
        repo.wfm_registrar_turnover(_user(ROLE_SUPERVISOR), "OPA", 77, HOJE.isoformat(), "Chefe ZZTESTE")
    assert erro.value.status_code == 403 and "próprio" in erro.value.detail
    assert not repo.sqls and repo.commits == 0


def test_corrida_unique_vira_409_e_nao_500():
    class Integrity(Exception):
        pass

    class Cur2(_Cursor):
        def execute(self, sql, params=()):
            if sql.startswith("INSERT INTO dbo.usuarios_desligamento"):
                raise Integrity("Violation of UNIQUE KEY constraint (2627)")
            super().execute(sql, params)

    class Conn2(_Conn):
        def cursor(self):
            return Cur2(self.repo)

    repo = RepoFalso()
    repo._connect = lambda: Conn2(repo)
    with pytest.raises(HTTPException) as erro:
        _registrar(repo, data=HOJE.isoformat())
    assert erro.value.status_code == 409 and erro.value.detail == "Turnover já registrado para este colaborador."
    assert not repo._ops("INSERT INTO dbo.wfm_presencas") and not repo.status_chamadas

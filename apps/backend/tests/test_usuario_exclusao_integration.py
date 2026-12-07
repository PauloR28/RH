"""Exclusão lógica de usuário (05/dez/2026) contra o banco de DEV (pulada sem banco).

Desativado/excluído some das listas de atribuição, continua no histórico do WFM do período em que tem escala (marcado) e
não recebe dias novos; excluir não apaga a linha; e-mail do excluído dá 409 claro; o Administrador reativa."""

from __future__ import annotations

import uuid

import pytest
from _integracao_dev import repositorio_dev
from fastapi import HTTPException

from rh_api.auth import AuthenticatedUser
from rh_api.rbac import ROLE_ADMIN, ROLE_CONTROL_DESK, ROLE_OPERATOR, ROLE_SUPERVISOR, get_role_permissions
from rh_api.services import acesso_cache

MES, MES_VAZIO = "2027-02", "2027-03"
PREFIXO_EMAIL = "zzteste_exclog_"


def _user(perfil, id_usuario, operacoes=(), nome="Teste"):
    return AuthenticatedUser(
        username=f"zzteste_{perfil}_{id_usuario}", id_usuario=id_usuario, nome=nome, perfil=perfil,
        operacoes=frozenset(operacoes), permissions=frozenset(get_role_permissions(perfil)),
    )


@pytest.fixture()
def cenario():
    repo = repositorio_dev()
    chave = f"ZZTESTE_EX{uuid.uuid4().hex[:4].upper()}"
    admin = _user(ROLE_ADMIN, 1, nome="Adm")

    def mk(nome, perfil=ROLE_OPERATOR, sups=()):
        email = f"{PREFIXO_EMAIL}{uuid.uuid4().hex[:10]}@example.com"
        dados = {"nome": nome, "email": email, "perfil": perfil, "operacoes": [chave], "supervisores": list(sups)}
        return repo.mon_create_usuario(admin, dados)["id_usuario"], email

    try:
        repo.upsert_configuration_item("operacoes", {"chave": chave, "nome": chave, "ativo": True})
        sup, _ = mk("ZZTESTE Sup", ROLE_SUPERVISOR)
        (fica, _), (sai, email_sai) = mk("ZZTESTE Fica", sups=[sup]), mk("ZZTESTE Sai", sups=[sup])
        yield {"repo": repo, "admin": admin, "op": chave, "fica": fica, "sai": sai, "email_sai": email_sai,
               "cd": _user(ROLE_CONTROL_DESK, 9102, [chave], "CD")}
    finally:
        conn = repo._connect()
        try:
            cur = conn.cursor()
            for tabela in ("wfm_pausas", "wfm_operacao_config", "wfm_escala_itens", "wfm_escalas", "wfm_presencas",
                           "wfm_operador_contratos", "wfm_turno_personalizacoes", "wfm_turnos", "wfm_contratos"):
                cur.execute(f"DELETE FROM dbo.{tabela} WHERE operacao = ?", (chave,))  # nosec B608
            cur.execute("SELECT id_usuario FROM dbo.usuarios WHERE email LIKE ?", (f"{PREFIXO_EMAIL}%",))
            for (id_usuario,) in cur.fetchall():
                cur.execute("DELETE FROM dbo.usuarios_supervisores WHERE id_operador = ? OR id_supervisor = ?", (id_usuario, id_usuario))
                cur.execute("DELETE FROM dbo.usuarios_operacoes WHERE id_usuario = ?", (id_usuario,))
                cur.execute("DELETE FROM dbo.usuarios_operacoes_historico WHERE id_usuario = ?", (id_usuario,))
                cur.execute("DELETE FROM dbo.usuarios WHERE id_usuario = ?", (id_usuario,))
            cur.execute("DELETE FROM dbo.operacoes WHERE chave = ?", (chave,))
            conn.commit()
        finally:
            conn.close()


def _nomes(escala):
    return {o["id_usuario"]: (o["nome"], o.get("situacao")) for o in escala["operadores"]}


def test_desativado_e_excluido_ficam_no_historico_e_fora_da_atribuicao(cenario):
    repo, cd, op, fica, sai, admin = cenario["repo"], cenario["cd"], cenario["op"], cenario["fica"], cenario["sai"], cenario["admin"]
    repo.wfm_save_turno(cd, {"operacao": op, "codigo": "M", "nome": "M", "entrada": "08:00", "saida": "16:00"})
    turno = {t["codigo"]: t["id_turno"] for t in repo.wfm_list_turnos(cd, op)}["M"]
    itens = [{"id_operador": i, "data": f"{MES}-{d:02d}", "id_turno": turno, "versao_linha": None} for i in (fica, sai) for d in (2, 3)]
    assert repo.wfm_salvar_itens(cd, op, MES, itens)["alteradas"] == 4

    repo.set_system_user_status(sai, {"acao": "desativar", "justificativa": "ZZTESTE"}, actor=admin)
    assert acesso_cache.status_sem_acesso(sai) == "Inativo"  # foto real do banco: o token antigo dele vira 401
    assert acesso_cache.status_sem_acesso(fica) is None
    nomes = _nomes(repo.wfm_get_escala(cd, op, MES))
    assert nomes[sai] == ("ZZTESTE SAI (inativo)", "inativo") and nomes[fica][1] == "ativo"
    assert sai not in _nomes(repo.wfm_get_escala(cd, op, MES_VAZIO))  # mês sem registro dele: some
    assert sai in {i["id_operador"] for i in repo.wfm_get_escala(cd, op, MES)["itens"]}
    # não recebe dias novos
    with pytest.raises(HTTPException) as erro:
        repo.wfm_salvar_itens(cd, op, MES, [{"id_operador": sai, "data": f"{MES}-04", "id_turno": turno, "versao_linha": None}])
    assert erro.value.status_code == 409 and "não está ativo" in erro.value.detail

    # excluir: lógico, histórico mantido, some da lista de usuários, e-mail ocupado com 409 claro
    repo.delete_system_user(sai, actor=admin, justificativa="ZZTESTE exclusão lógica")
    conn = repo._connect()
    try:
        cur = conn.cursor()
        cur.execute("SELECT status, excluido_em, excluido_por FROM dbo.usuarios WHERE id_usuario = ?", (sai,))
        status, excluido_em, excluido_por = cur.fetchone()
        cur.execute("SELECT COUNT(*) FROM dbo.wfm_escala_itens WHERE operacao = ? AND id_operador = ?", (op, sai))
        assert cur.fetchone()[0] == 2
        cur.execute("SELECT COUNT(*) FROM dbo.usuarios_operacoes WHERE id_usuario = ?", (sai,))
        assert cur.fetchone()[0] == 1
    finally:
        conn.close()
    assert status == "Excluido" and excluido_em is not None and excluido_por
    assert _nomes(repo.wfm_get_escala(cd, op, MES))[sai] == ("ZZTESTE SAI (excluído)", "excluido")
    assert sai not in {u["id_usuario"] for u in repo.list_system_users(search=PREFIXO_EMAIL)}
    assert sai in {u["id_usuario"] for u in repo.list_system_users(search=PREFIXO_EMAIL, status_usuario="excluido")}
    with pytest.raises(HTTPException) as erro:
        repo.create_system_user({"nome": "ZZTESTE Novo", "email": cenario["email_sai"], "login": f"zzteste_{uuid.uuid4().hex[:6]}",
                                 "perfil": ROLE_OPERATOR, "senha": "Zz!teste12345"}, actor=admin)
    assert erro.value.status_code == 409 and "excluído com este e-mail" in erro.value.detail

    # reativar (Administrador): volta para a escala de atribuição
    repo.set_system_user_status(sai, {"acao": "ativar", "justificativa": "ZZTESTE"}, actor=admin)
    assert _nomes(repo.wfm_get_escala(cd, op, MES_VAZIO))[sai] == ("ZZTESTE SAI", "ativo")
    assert acesso_cache.status_sem_acesso(sai) is None

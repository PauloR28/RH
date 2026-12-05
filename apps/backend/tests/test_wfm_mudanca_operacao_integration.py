"""WFM — operador que mudou de operação (bug de 05/12/2026, CRF -> NEWE).

Os dias da escala da operação antiga ficam como histórico e não podem barrar a escala da operação nova
("... já está escalado em ... Ajuste o horário"). Integração contra o banco de DEV (pulada sem banco)."""

from __future__ import annotations

import uuid
from datetime import date

import pytest
from _integracao_dev import repositorio_dev

from rh_api.auth import AuthenticatedUser
from rh_api.rbac import ROLE_ADMIN, ROLE_CONTROL_DESK, ROLE_OPERATOR, ROLE_SUPERVISOR, get_role_permissions

MES = "2027-01"
PREFIXO_EMAIL = "zzteste_mudop_"


def _user(perfil, id_usuario, operacoes=(), nome="Teste"):
    return AuthenticatedUser(
        username=f"zzteste_{perfil}_{id_usuario}", id_usuario=id_usuario, nome=nome, perfil=perfil,
        operacoes=frozenset(operacoes), permissions=frozenset(get_role_permissions(perfil)),
    )


def _itens(id_operador, id_turno, dias):
    return [{"id_operador": id_operador, "data": f"{MES}-{d:02d}", "id_turno": id_turno, "versao_linha": None} for d in dias]


@pytest.fixture()
def cenario():
    repo = repositorio_dev()
    suf = uuid.uuid4().hex[:4].upper()
    a, b = f"ZZTESTE_MA{suf}", f"ZZTESTE_MB{suf}"
    admin = _user(ROLE_ADMIN, 1, nome="Adm")
    for chave in (a, b):
        repo.upsert_configuration_item("operacoes", {"chave": chave, "nome": chave, "ativo": True})

    def mk(nome, perfil, ops, sups=()):
        return repo.mon_create_usuario(
            admin, {"nome": nome, "email": f"{PREFIXO_EMAIL}{uuid.uuid4().hex[:10]}@example.com", "perfil": perfil,
                    "operacoes": list(ops), "supervisores": list(sups)},
        )["id_usuario"]

    sup_a, sup_b = mk("ZZTESTE SupA", ROLE_SUPERVISOR, [a]), mk("ZZTESTE SupB", ROLE_SUPERVISOR, [b])
    op = mk("ZZTESTE Oper", ROLE_OPERATOR, [a], [sup_a])
    eq_b = repo.eqa_salvar(admin, {"nome": "ZZTESTE EqB", "operacao": b, "id_supervisor": sup_b})["id_equipe"]
    try:
        yield {"repo": repo, "admin": admin, "a": a, "b": b, "op": op, "sup_b": sup_b, "eq_b": eq_b,
               "cd": _user(ROLE_CONTROL_DESK, 9101, [a, b], "CD")}
    finally:
        conn = repo._connect()
        try:
            cur = conn.cursor()
            for chave in (a, b):
                for tabela in ("wfm_trocas", "wfm_pausas", "wfm_operacao_config", "wfm_escala_itens", "wfm_escalas", "wfm_presencas",
                               "wfm_operador_contratos", "wfm_turno_personalizacoes", "wfm_turnos", "wfm_contratos", "equipes_operacao"):
                    cur.execute(f"DELETE FROM dbo.{tabela} WHERE operacao = ?", (chave,))  # nosec B608
            cur.execute("SELECT id_usuario FROM dbo.usuarios WHERE email LIKE ?", (f"{PREFIXO_EMAIL}%",))
            for (id_usuario,) in cur.fetchall():
                cur.execute("DELETE FROM dbo.usuarios_supervisores WHERE id_operador = ? OR id_supervisor = ?", (id_usuario, id_usuario))
                cur.execute("DELETE FROM dbo.usuarios_operacoes WHERE id_usuario = ?", (id_usuario,))
                cur.execute("DELETE FROM dbo.usuarios_operacoes_historico WHERE id_usuario = ?", (id_usuario,))
                cur.execute("DELETE FROM dbo.usuarios WHERE id_usuario = ?", (id_usuario,))
            cur.execute("DELETE FROM dbo.operacoes WHERE chave IN (?, ?)", (a, b))
            conn.commit()
        finally:
            conn.close()


def test_operador_que_mudou_de_operacao_entra_na_escala_nova_sem_apagar_a_antiga(cenario):
    repo, cd, a, b, op = cenario["repo"], cenario["cd"], cenario["a"], cenario["b"], cenario["op"]
    # vínculos na operação A: contrato, turno, horário personalizado e dias na escala
    contratos = {i["codigo"]: i["id_contrato"] for i in repo.wfm_list_contratos(cd, a)}
    repo.wfm_set_contrato_operador(cd, a, op, contratos["CLT8"], date(2026, 12, 1))
    repo.wfm_save_turno(cd, {"operacao": a, "codigo": "M", "nome": "M", "entrada": "08:00", "saida": "16:00"})
    turno_a = {t["codigo"]: t["id_turno"] for t in repo.wfm_list_turnos(cd, a)}["M"]
    repo.wfm_salvar_personalizacao(cd, {"operacao": a, "id_turno": turno_a, "id_operador": op, "entrada": "08:30", "saida": "16:30"})
    repo.wfm_salvar_itens(cd, a, MES, _itens(op, turno_a, range(4, 9)))

    # muda de operação pelo cadastro (o operador só pode ter 1 operação)
    repo.mon_update_usuario(cenario["admin"], op, {"operacoes": [b], "supervisores": [cenario["sup_b"]], "id_equipe": cenario["eq_b"]})

    repo.wfm_save_turno(cd, {"operacao": b, "codigo": "T", "nome": "T", "entrada": "09:00", "saida": "17:00"})
    turno_b = {t["codigo"]: t["id_turno"] for t in repo.wfm_list_turnos(cd, b)}["T"]
    # antes da correção: 422 "... já está escalado em None em 04/01/2027, das 08:30 às 16:30"
    assert repo.wfm_salvar_itens(cd, b, MES, _itens(op, turno_b, range(4, 9)))["alteradas"] == 5

    # histórico da operação antiga intacto
    conn = repo._connect()
    try:
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM dbo.wfm_escala_itens WHERE operacao = ? AND id_operador = ?", (a, op))
        assert cur.fetchone()[0] == 5
        cur.execute("SELECT COUNT(*) FROM dbo.wfm_turno_personalizacoes WHERE operacao = ? AND id_operador = ?", (a, op))
        assert cur.fetchone()[0] == 1
        cur.execute("SELECT COUNT(*) FROM dbo.wfm_operador_contratos WHERE operacao = ? AND id_operador = ?", (a, op))
        assert cur.fetchone()[0] == 1
    finally:
        conn.close()

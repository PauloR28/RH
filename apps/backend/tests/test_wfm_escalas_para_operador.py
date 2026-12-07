"""Escalas disponíveis ao cadastrar operador novo (06/dez/2026). Sem banco: cursor roteirizado, dados ZZTESTE."""

from __future__ import annotations

from datetime import date

import pytest
from fastapi import HTTPException

from rh_api.auth import AuthenticatedUser
from rh_api.rbac import ROLE_CONTROL_DESK, ROLE_OPERATOR, ROLE_SUPERVISOR, get_role_permissions
from rh_api.repositories.wfm_gestao import WfmGestaoRepositoryMixin

HOJE = date(2026, 12, 6)


def _user(perfil, operacoes=("ZZTESTE",), sem=()):
    return AuthenticatedUser(username=f"u_{perfil}", id_usuario=5, nome="Chefe ZZTESTE", perfil=perfil, operacoes=frozenset(operacoes),
                             permissions=frozenset(set(get_role_permissions(perfil)) - set(sem)))


def _item(chave, base="ZZTESTE", principal=True, ativa=True, versao=0, fechada=False, aprov="RASCUNHO"):
    return {"chave": chave, "nome": f"Escala {chave}", "operacao_base": base, "principal": principal, "ativa": ativa,
            "versao_publicada": versao, "fechada": fechada, "aprovacao": aprov}


class _Cur:
    def __init__(self, turnos):
        self.turnos, self.chave = turnos, None

    def execute(self, sql, params=()):
        self.chave = params[0]

    def fetchall(self):
        return self.turnos.get(self.chave, [])


class _Conn:
    def __init__(self, turnos):
        self.turnos = turnos

    def cursor(self):
        return _Cur(self.turnos)

    def close(self):
        pass


class _Repo(WfmGestaoRepositoryMixin):
    def __init__(self, por_mes, turnos):
        self.por_mes, self.turnos = por_mes, turnos

    def wfm_gestao_escalas(self, user, ano_mes):
        return {"itens": self.por_mes.get(ano_mes, [])}

    def _connect(self):
        return _Conn(self.turnos)


TURNO = [(7, "T1", "Manhã", "08:00:00", "14:20:00", "1111100")]


def test_lista_escalas_ativas_com_turnos_e_meses():
    repo = _Repo({"2026-12": [_item("ZZTESTE"), _item("ZZTESTE::X", principal=False), _item("ZZTESTE::OFF", ativa=False), _item("OUTRA", base="OUTRA")],
                  "2027-01": [_item("ZZTESTE"), _item("ZZTESTE::X", principal=False)]},
                 {"ZZTESTE": TURNO, "ZZTESTE::X": []})
    r = repo.wfm_escalas_para_operador(_user(ROLE_SUPERVISOR), "ZZTESTE", hoje=HOJE)
    assert r["hoje"] == "2026-12-06"
    assert [e["chave"] for e in r["escalas"]] == ["ZZTESTE"]  # sem turno ativo, a escala sai; inativa e de outra operação não entram
    esc = r["escalas"][0]
    assert esc["turnos"] == [{"id_turno": 7, "codigo": "T1", "nome": "Manhã", "entrada": "08:00", "saida": "14:20", "weekdays": [0, 1, 2, 3, 4]}]
    assert [m["ano_mes"] for m in esc["meses"]] == ["2026-12", "2027-01"]
    assert all(m["motivo_bloqueio"] is None for m in esc["meses"])


@pytest.mark.parametrize("campos,motivo", [({"versao": 1}, "publicada"), ({"fechada": True}, "fechada"), ({"aprov": "EM_APROVACAO"}, "em_aprovacao"), ({"aprov": "APROVADA"}, "em_aprovacao")])
def test_mes_publicado_fechado_ou_em_aprovacao_bloqueia(campos, motivo):
    repo = _Repo({"2026-12": [_item("ZZTESTE", **campos)], "2027-01": [_item("ZZTESTE")]}, {"ZZTESTE": TURNO})
    meses = repo.wfm_escalas_para_operador(_user(ROLE_SUPERVISOR), "ZZTESTE", hoje=HOJE)["escalas"][0]["meses"]
    assert [m["motivo_bloqueio"] for m in meses] == [motivo, None]


def test_virada_de_ano():
    repo = _Repo({"2026-12": [_item("ZZTESTE")], "2027-01": [_item("ZZTESTE")]}, {"ZZTESTE": TURNO})
    assert [m["ano_mes"] for m in repo.wfm_escalas_para_operador(_user(ROLE_CONTROL_DESK), "ZZTESTE", hoje=date(2026, 12, 31))["escalas"][0]["meses"]] == ["2026-12", "2027-01"]


def test_fora_do_escopo_e_recusado_sem_listar_nada():
    repo = _Repo({"2026-12": [_item("OUTRA", base="OUTRA")]}, {"OUTRA": TURNO})
    with pytest.raises(HTTPException) as e:
        repo.wfm_escalas_para_operador(_user(ROLE_SUPERVISOR), "OUTRA", hoje=HOJE)
    assert e.value.status_code == 403


def test_sem_permissao_de_editar_ou_perfil_proprio_devolve_vazio():
    repo = _Repo({"2026-12": [_item("ZZTESTE")], "2027-01": [_item("ZZTESTE")]}, {"ZZTESTE": TURNO})
    assert repo.wfm_escalas_para_operador(_user(ROLE_SUPERVISOR, sem={"wfm.escala.editar"}), "ZZTESTE", hoje=HOJE)["escalas"] == []
    assert repo.wfm_escalas_para_operador(_user(ROLE_OPERATOR), "ZZTESTE", hoje=HOJE)["escalas"] == []


def test_operacao_obrigatoria():
    with pytest.raises(HTTPException) as e:
        _Repo({}, {}).wfm_escalas_para_operador(_user(ROLE_CONTROL_DESK), " ", hoje=HOJE)
    assert e.value.status_code == 400

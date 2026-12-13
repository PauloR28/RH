"""Presença única por pessoa+dia na operação (08/12/2026): leitura entre as escalas "OP" e "OP::ESCALA". Sem banco real."""

from __future__ import annotations

import sqlite3
from datetime import date, datetime
from types import SimpleNamespace

import pytest

from rh_api.repositories.diario import DiarioRepositoryMixin
from rh_api.repositories.painel import juntar_coletas
from rh_api.repositories.wfm_escala import WfmEscalaRepositoryMixin
from rh_api.repositories.wfm_presenca_status import chaves_da_operacao, ler_presencas
from rh_api.services import equipe_operador as eo
from rh_api.services.wfm_presenca_status import PRESENCA_AUTOMATICA as AUTO

DIA = date(2026, 12, 2)
ESCALA = "CRF::ESCALA-PADRAO"

sqlite3.register_adapter(date, date.isoformat)
sqlite3.register_converter("DATE", lambda b: date.fromisoformat(b.decode()))
sqlite3.register_converter("DATETIME", lambda b: datetime.fromisoformat(b.decode()))


def _banco(*presencas) -> sqlite3.Connection:
    con = sqlite3.connect(":memory:", detect_types=sqlite3.PARSE_DECLTYPES)
    con.execute("ATTACH ':memory:' AS dbo")
    con.execute("CREATE TABLE dbo.wfm_presencas (operacao TEXT, id_operador INT, data DATE, status TEXT, observacao TEXT, "
                "lancado_por TEXT, atualizado_em DATETIME)")
    for operacao, id_operador, status, autor, hora in presencas:
        con.execute("INSERT INTO dbo.wfm_presencas VALUES (?, ?, ?, ?, NULL, ?, ?)",
                    (operacao, id_operador, DIA, status, autor, f"2026-12-02 {hora:02d}:00:00"))
    return con


def _status(con, operacao=ESCALA, ids=(7,)) -> list[str]:
    return [r[2] for r in ler_presencas(con.cursor(), operacao, DIA, DIA, ids)]


def test_presenca_so_na_chave_irma_aparece_nos_dois_sentidos():
    assert _status(_banco(("CRF", 7, "PRESENTE", AUTO, 8))) == ["PRESENTE"]
    assert _status(_banco((ESCALA, 7, "PRESENTE", AUTO, 8)), operacao="CRF") == ["PRESENTE"]


@pytest.mark.parametrize("linhas, esperado", [
    # manual na irmã vence a automática da chave exata, mesmo mais antigo
    ([(ESCALA, 7, "PRESENTE", AUTO, 9), ("CRF", 7, "FALTA", "Supervisora", 8)], "FALTA"),
    # entre manuais (ou entre automáticas), a chave exata vence a irmã mais recente
    ([(ESCALA, 7, "FALTA", "A", 8), ("CRF", 7, "ATESTADO", "B", 9)], "FALTA"),
    ([(ESCALA, 7, "PRESENTE", AUTO, 8), ("CRF", 7, "FALTA", AUTO, 9)], "PRESENTE"),
    # entre irmãs, manual vence automática mais recente
    ([("CRF", 7, "FALTA", "Supervisora", 8), ("CRF::OUTRA", 7, "PRESENTE", AUTO, 9)], "FALTA"),
    # empate: atualizado_em mais recente
    ([("CRF", 7, "FALTA", "A", 8), ("CRF::OUTRA", 7, "ATESTADO", "B", 9)], "ATESTADO"),
])
def test_precedencia_manual_exata_recente(linhas, esperado):
    assert _status(_banco(*linhas)) == [esperado]
    assert _status(_banco(*reversed(linhas))) == [esperado]


def test_outra_operacao_base_e_outro_operador_nao_vazam():
    con = _banco(("OUTRA", 7, "PRESENTE", AUTO, 8), ("CRFX", 7, "PRESENTE", AUTO, 8), ("CRFX::A", 7, "PRESENTE", AUTO, 8),
                 ("CRF", 8, "PRESENTE", AUTO, 8))
    assert _status(con) == []
    assert _status(con, ids=()) == []


def test_curingas_da_chave_sao_escapados():
    assert chaves_da_operacao("A_B%C[1]::X") == ("A_B%C[1]", "A[_]B[%]C[[]1]::%")


@pytest.mark.parametrize("chave_presenca, pendentes", [("CRF", 0), ("OUTRA", 1)])
def test_pendencia_considera_a_chave_irma(chave_presenca, pendentes):
    con = _banco((chave_presenca, 7, "PRESENTE", AUTO, 8))
    con.execute("CREATE TABLE dbo.wfm_turnos (id_turno INT, tipo TEXT)")
    con.execute("CREATE TABLE dbo.wfm_escala_itens (operacao TEXT, id_operador INT, data DATE, id_turno INT)")
    con.execute("INSERT INTO dbo.wfm_turnos VALUES (1, 'TRABALHO')")
    con.execute("INSERT INTO dbo.wfm_escala_itens VALUES (?, 7, ?, 1)", (ESCALA, DIA))

    class Repo(WfmEscalaRepositoryMixin):
        def _connect(self):
            return SimpleNamespace(cursor=con.cursor, commit=con.commit, close=lambda: None)

        def _wfm_exigir_operacao(self, cursor, user, operacao, **_):
            return operacao

        def _wfm_operadores_visiveis(self, cursor, user, operacao, **_):
            return [{"id_usuario": 7, "nome": "Operadora Teste"}]

        def _wfm_turnover_herdado(self, *args):
            return set()

    assert Repo().wfm_pendencias_presenca(None, ESCALA, DIA.isoformat(), DIA.isoformat())["total"] == pendentes


# ------------------------------------------------------------------ FALTA manual x PRESENTE automática: Diário, ficha e Painel
def test_diario_conta_a_falta_manual_e_nao_a_presenca_automatica():
    con = _banco((ESCALA, 7, "PRESENTE", AUTO, 9), ("CRF", 7, "FALTA", "Supervisora", 8))
    r = DiarioRepositoryMixin._db_presenca_do_dia(SimpleNamespace(), con.cursor(), "CRF", DIA)
    assert (r["lancamentos"], r["presentes"], r["faltas"]) == (1, 0, 1)


def test_ficha_do_operador_mostra_a_falta_manual_mesmo_com_automatica_na_escala_principal():
    registros = [{"data": DIA, "status": "PRESENTE", "lancado_por": AUTO, "operacao": ESCALA},
                 {"data": DIA, "status": "FALTA", "lancado_por": "Supervisora", "operacao": "CRF"}]
    for linhas in (registros, registros[::-1]):
        assert eo.classificar_dias(linhas, {}, ESCALA)[DIA]["status"] == "FALTA"


def test_painel_do_gestor_fica_com_a_falta_manual():
    def parte(chave, status_dia, autor):
        presenca = {"status": status_dia, "lancado_por": autor, "operacao": chave, "atualizado_em": None}
        return {"chave": chave, "operadores": [{"id_usuario": 7, "nome": "Operadora Teste"}], "nomes": {},
                "dias_escala": [{"id_operador": 7, "data": DIA, "trabalha": True}], "presencas": {(7, DIA): presenca},
                "extras": {}, "versoes": [], "trocas": [], "aprovacoes": []}

    auto, manual = parte("CRF", "PRESENTE", AUTO), parte(ESCALA, "FALTA", "Supervisora")
    for partes in ([auto, manual], [manual, auto]):
        assert juntar_coletas(partes)["presencas"][(7, DIA)]["status"] == "FALTA"


"""Chamada por módulo (V092): turma, presença e liberação de prova. Acesso pela regra única de treinamento_acesso."""

from __future__ import annotations

import logging
from datetime import date

from fastapi import HTTPException, status

from . import treinamento_acesso as acesso
from .helpers import normalize_text
from .wfm_presenca_status import ROTULO_SISTEMA

_ABERTAS = ("em_andamento", "pendente_chamada")
_OBSERVACAO = "Treinamento"
logger = logging.getLogger(__name__)


def _erro(codigo: int, texto: str) -> None:
    raise HTTPException(status_code=codigo, detail=texto)


def _chave_turma(a: dict) -> tuple:
    """A mesma ocorrência da tela: data, local e ministrante."""
    return (a.get("data_prevista") or None, normalize_text(a.get("local")), normalize_text(a.get("ministrante")))


def _contexto(repository, user, id_item: int, id_onboarding: int) -> tuple[dict, dict, list[dict]]:
    """(treinamento, módulo, turma) já conferidos. Quem entrou depois na ocorrência aparece na lista."""
    acesso.exigir_nao_operador(user)
    referencia = repository.alvos_das_atribuicoes([int(id_onboarding)])
    if not referencia:
        _erro(status.HTTP_404_NOT_FOUND, "Treinamento do participante não encontrado.")
    # A referência é conferida antes de qualquer leitura da turma.
    acesso.exigir_atribuicoes_no_escopo(repository, user, [id_onboarding])
    id_trilha = int(referencia[0]["trilha_id"])
    trilha = repository.get_onboarding_trilha(id_trilha)
    modulo = next((i for i in trilha.get("itens") or [] if int(i["id_item"]) == int(id_item)), None)
    if not modulo:
        _erro(status.HTTP_404_NOT_FOUND, "Módulo não encontrado neste treinamento.")

    todas = repository.atribuicoes_para_chamada(id_trilha)
    ref = next((a for a in todas if int(a["id_onboarding"]) == int(id_onboarding)), None)
    if not ref:
        _erro(status.HTTP_404_NOT_FOUND, "Treinamento do participante não encontrado.")
    encerrada = ref.get("status") not in _ABERTAS
    turma = [
        a for a in todas
        if _chave_turma(a) == _chave_turma(ref)
        # Reaberta depois de encerrada sem chamada nenhuma: valem todos os do mesmo status.
        and (a.get("status") == ref.get("status") and (a.get("tem_chamada") or not ref.get("tem_chamada"))
             if encerrada else a.get("status") in _ABERTAS)
    ]
    # Linha de candidato é recrutamento: sem `onboarding.editar`, não entra na lista.
    if not user.has_permission("onboarding.editar"):
        turma = [a for a in turma if a.get("id_registro") is None]
    if turma:
        acesso.exigir_atribuicoes_no_escopo(repository, user, [a["id_onboarding"] for a in turma])
    return trilha, modulo, turma


def ler_chamada(repository, user, id_item: int, id_onboarding: int) -> dict:
    _trilha, _modulo, turma = _contexto(repository, user, id_item, id_onboarding)
    gravadas = repository.chamada_do_modulo(id_item)
    linhas = [(a, gravadas.get(int(a["id_onboarding"])) or {}) for a in turma]
    datas = [g["data_modulo"] for _a, g in linhas if g.get("data_modulo")]
    return {
        "tem_prova": repository.id_prova_ativa(id_item) is not None,
        "data_modulo": str(max(datas))[:10] if datas else None,
        "participantes": [
            {
                "id_onboarding": int(a["id_onboarding"]),
                "nome": a.get("nome") or f"Registro {a.get('id_registro') or a.get('id_usuario')}",
                "tem_usuario": a.get("id_usuario") is not None,
                "presente": bool(g.get("presente")),
                "prova_liberada": bool(g.get("prova_id")),
            }
            for a, g in linhas
        ],
    }


def salvar_chamada(repository, user, id_item: int, id_onboarding: int, data_modulo: date, participantes: list[dict]) -> dict:
    """Confere TODOS antes de gravar qualquer um."""
    if data_modulo > date.today():
        _erro(status.HTTP_400_BAD_REQUEST, "A data do módulo não pode ser futura.")
    trilha, modulo, turma = _contexto(repository, user, id_item, id_onboarding)
    por_id = {int(a["id_onboarding"]): a for a in turma}
    ids = [int(p["id_onboarding"]) for p in participantes]
    if not ids or len(ids) != len(set(ids)) or set(ids) - set(por_id):
        _erro(status.HTTP_400_BAD_REQUEST, "A lista de participantes mudou. Abra a chamada novamente.")

    gravadas = repository.chamada_do_modulo(id_item)
    id_prova = repository.id_prova_ativa(id_item)
    linhas = []
    for p in participantes:
        alvo = por_id[int(p["id_onboarding"])]
        liberada = (gravadas.get(int(p["id_onboarding"])) or {}).get("prova_id")
        presente, liberar = bool(p.get("presente")), bool(p.get("liberar_prova"))
        if acesso.eh_a_propria(repository, user, alvo):
            # A lista vem inteira: a própria linha sem mudança é só ignorada, para não travar a turma.
            antes = bool((gravadas.get(int(p["id_onboarding"])) or {}).get("presente"))
            if presente != antes or (liberar and not liberada):
                _erro(status.HTTP_403_FORBIDDEN, "Você não pode marcar a própria presença nem liberar a própria prova.")
            continue
        if liberada and not presente:
            _erro(status.HTTP_409_CONFLICT, "Prova já liberada: a presença não pode ser alterada.")
        if liberar and not liberada:
            if not presente:
                _erro(status.HTTP_400_BAD_REQUEST, "A prova só pode ser liberada para quem está presente.")
            if id_prova is None:
                _erro(status.HTTP_400_BAD_REQUEST, "Este módulo não tem prova.")
            if alvo.get("id_usuario") is None:
                _erro(status.HTTP_400_BAD_REQUEST, "Participante sem usuário no Conecta não recebe prova.")
        linhas.append({
            "id_onboarding": int(p["id_onboarding"]),
            "id_usuario": alvo.get("id_usuario"),
            "id_registro": alvo.get("id_registro"),
            "presente": presente,
            # Versão congelada: a que já estava liberada, ou a ativa no momento da liberação.
            "prova_id": liberada or (id_prova if liberar else None),
        })

    encerradas = repository.salvar_chamada_modulo(
        int(trilha["id_trilha"]), id_item, modulo.get("titulo") or "", data_modulo, linhas, actor=user.username
    )
    avisos = _lancar_na_presenca_wfm(repository, user, trilha, data_modulo, linhas, gravadas, por_id)
    return {"success": True, "salvos": len(linhas), "encerradas": encerradas, "avisos": avisos}


def _lancar_na_presenca_wfm(repository, user, trilha: dict, data_modulo: date, linhas: list[dict], antes: dict, turma: dict) -> list[dict]:
    """Ponto ÚNICO que reflete a chamada na escala: lança PRESENTE só com turno de trabalho e dia sem lançamento. Nunca
    altera nem remove; o que não for lançado volta como aviso. Roda depois da chamada gravada e nunca a derruba."""
    avisos: list[dict] = []
    for linha in linhas:
        id_usuario = linha.get("id_usuario")
        if id_usuario is None:
            continue
        anterior = antes.get(linha["id_onboarding"]) or {}
        try:
            motivos = []
            dia_antes = str(anterior.get("data_modulo") or "")[:10]
            if anterior.get("presente") and (not linha["presente"] or dia_antes != data_modulo.isoformat()):
                if repository.wfm_dia_para_treinamento(id_usuario, date.fromisoformat(dia_antes), None)["lancamentos"]:
                    motivos.append(f"presença de {date.fromisoformat(dia_antes):%d/%m} mantida na escala; confira")
            if linha["presente"]:
                motivo = _lancar_presente(repository, user, trilha, int(id_usuario), data_modulo)
                if motivo:
                    motivos.append(motivo)
        except Exception:  # noqa: BLE001 - a chamada já está gravada
            logger.warning("Falha ao lançar presença de treinamento do usuário %s.", id_usuario, exc_info=True)
            motivos = ["não foi possível lançar na escala"]
        nome = turma[linha["id_onboarding"]].get("nome") or f"Usuário {id_usuario}"
        avisos += [{"nome": nome, "motivo": motivo} for motivo in motivos]
    return avisos


def _lancar_presente(repository, user, trilha: dict, id_usuario: int, data_modulo: date) -> str | None:
    """None = lançado (ou já lançado por treinamento); texto = por que não."""
    dia = repository.wfm_dia_para_treinamento(id_usuario, data_modulo, trilha.get("id_operacao"))
    if dia["lancamentos"]:
        codigo, observacao = dia["lancamentos"][0]
        if codigo == "PRESENTE" and observacao == _OBSERVACAO:
            return None
        return f"já lançado: {ROTULO_SISTEMA.get(codigo, codigo)}"
    if not dia["operacoes"]:
        return "sem turno de trabalho no dia"
    for operacao in dia["operacoes"]:
        feito = repository.wfm_lancar_presenca(
            user, operacao, id_usuario, data_modulo, "PRESENTE", _OBSERVACAO, por_treinamento=True
        )
        if not feito["success"]:
            return "já há lançamento no dia"
    return None

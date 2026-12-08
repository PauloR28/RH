"""Regra única de acesso aos dados de Treinamentos (07/dez/2026).

  * Quem NÃO tem permissão de gestão (Operador, Colaborador...) só enxerga o que é dele, identificado pelo id do usuário
    (e pelos registros de candidato ligados ao e-mail dele, o mesmo vínculo de "Meus treinamentos"). Nunca pelo nome.
  * Ações de treinamento exigem `treinamentos.*`. Dados de processo seletivo (candidatos, vagas liberadas) continuam
    com as chaves `onboarding.*`: as chaves `treinamentos.*` não abrem recrutamento.
  * Gravações de quem tem operações vinculadas respeitam o escopo (services/operacao_escopo.py). Quem não tem operação
    e treinamento sem operação seguem como antes.
"""

from __future__ import annotations

from fastapi import HTTPException, status

from ..areas import TREINAMENTOS, area_ativa
from ..rbac import ROLE_OPERATOR, papel
from .helpers import normalize_text
from .operacao_escopo import (
    MENSAGEM_FORA_ESCOPO,
    exigir_trilha_visivel,
    ids_operacoes_do_usuario,
    usuario_restrito,
)

# Chaves de candidato/processo seletivo (as de sempre).
GESTAO_CANDIDATOS = ("onboarding.criar", "onboarding.editar", "onboarding.gerenciar")
# Chaves de treinamento: são elas que mandam nas ações de treinamento.
GESTAO_TREINAMENTOS = ("treinamentos.visualizar", "treinamentos.criar", "treinamentos.editar", "treinamentos.presenca")

# Permissões aceitas por rota (basta uma).
VER = ("onboarding.visualizar", "onboarding.editar", "treinamentos.visualizar")
CRIAR = ("treinamentos.criar",)
EDITAR = ("treinamentos.editar",)
CONTEUDO = ("treinamentos.criar", "treinamentos.editar")
PRESENCA = ("treinamentos.presenca",)
CHECKLIST = ("onboarding.editar", "treinamentos.editar")
RECRUTAMENTO = ("onboarding.editar",)

_CAMPOS_DE_PESSOA = ("criado_por", "atualizado_por", "termo_aceito_por")


def _tem(user, chaves) -> bool:
    return any(user.has_permission(chave) for chave in chaves)


def _eh_operador(user) -> bool:
    return papel(user.perfil) == ROLE_OPERATOR


def so_o_proprio(user) -> bool:
    """Operador: sempre, sem exceção. Demais: quando não têm nenhuma chave de gestão."""
    return _eh_operador(user) or not _tem(user, GESTAO_TREINAMENTOS + GESTAO_CANDIDATOS)


def ve_candidatos(user) -> bool:
    return not _eh_operador(user) and _tem(user, GESTAO_CANDIDATOS)


def _negar(texto: str = MENSAGEM_FORA_ESCOPO) -> None:
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=texto)


def _registros_proprios(repository, user) -> set[int]:
    return set(repository.ids_registro_do_email(user.email)) if user.email else set()


def _eh_ministrante(user, atribuicao: dict) -> bool:
    # Com e-mail gravado, só ele vale (evita homônimo); o nome só identifica quando não há e-mail.
    email = _chaves((atribuicao.get("ministrante_email"),))
    if email:
        return bool(email & _chaves((user.email, user.username)))
    return bool(_chaves((atribuicao.get("ministrante"),)) & _chaves((user.nome, user.email, user.username)))


def eh_a_propria(repository, user, atribuicao: dict) -> bool:
    """A linha é do próprio usuário: pelo id ou pelo registro de candidato ligado ao e-mail."""
    if user.id_usuario and int(atribuicao.get("id_usuario") or 0) == int(user.id_usuario):
        return True
    registro = atribuicao.get("id_registro")
    return registro is not None and int(registro) in _registros_proprios(repository, user)


def atribuicoes_visiveis(repository, user, atribuicoes: list[dict]) -> list[dict]:
    """Linha própria sempre; ministrante (menos Operador) vê a turma; linha de candidato exige `onboarding.*` de gestão e
    linha de colaborador exige `treinamentos.*`."""
    id_usuario = int(user.id_usuario or 0)
    registros = _registros_proprios(repository, user)
    operador = _eh_operador(user)
    candidatos = ve_candidatos(user)
    colaboradores = not operador and _tem(user, GESTAO_TREINAMENTOS)

    def visivel(item: dict) -> bool:
        if id_usuario and int(item.get("id_usuario") or 0) == id_usuario:
            return True
        if item.get("id_registro") is not None and int(item["id_registro"]) in registros:
            return True
        if not operador and _eh_ministrante(user, item):
            return True
        return candidatos if item.get("id_registro") is not None else colaboradores

    return [item for item in atribuicoes if visivel(item)]


def exigir_progresso_visivel(repository, user, id_registro: int) -> None:
    if ve_candidatos(user) or int(id_registro) in _registros_proprios(repository, user):
        return
    _negar("Você só pode consultar os seus próprios treinamentos.")


def sem_dados_de_pessoas(user, trilha: dict) -> dict:
    """Para quem só vê o próprio: o conteúdo do treinamento sai sem os logins de quem criou ou liberou anexos."""
    if not so_o_proprio(user):
        return trilha
    limpa = {k: v for k, v in trilha.items() if k not in _CAMPOS_DE_PESSOA}
    if "anexos" in limpa:
        limpa["anexos"] = [{k: v for k, v in a.items() if k not in _CAMPOS_DE_PESSOA} for a in limpa["anexos"] or []]
    return limpa


def exigir_nao_operador(user) -> None:
    if _eh_operador(user):
        _negar("Seu perfil não pode fazer a chamada de treinamentos.")


def ve_gabarito(repository, user, trilha: dict) -> bool:
    """Prova com gabarito: quem edita, ou o autor que pode criar, dentro da própria operação. Nunca para o Operador nem
    para participante deste treinamento; ser ministrante não basta."""
    autor = normalize_text(trilha.get("criado_por")).lower() == normalize_text(user.username).lower()
    if _eh_operador(user) or not (_tem(user, EDITAR) or (autor and _tem(user, CRIAR))):
        return False
    id_operacao = trilha.get("id_operacao")
    if usuario_restrito(user) and id_operacao and int(id_operacao) not in ids_operacoes_do_usuario(repository, user):
        return False
    return not any(eh_a_propria(repository, user, a) for a in repository.atribuicoes_para_chamada(int(trilha["id_trilha"])))


# ---------------------------------------------------------------- escopo de operação nas gravações
def exigir_trilha_no_escopo(repository, user, id_trilha: int) -> None:
    if usuario_restrito(user):
        exigir_trilha_visivel(repository, user, repository.get_onboarding_trilha(id_trilha))


def exigir_operacao_da_trilha(repository, user, id_operacao) -> None:
    """Operação informada ao criar/alterar um treinamento. Vazia = padrão para todas (comportamento mantido)."""
    if usuario_restrito(user) and id_operacao and int(id_operacao) not in ids_operacoes_do_usuario(repository, user):
        _negar()


def _chaves(valores) -> set[str]:
    return {normalize_text(v).lower() for v in valores or () if normalize_text(v)}


def usuarios_fora_do_escopo(repository, user, ids_usuarios) -> set[int]:
    """Usuários vinculados só a operações que não são as de quem grava. Usuário sem operação não entra (como antes)."""
    ids = sorted({int(i) for i in ids_usuarios or () if i})
    if not usuario_restrito(user) or not ids:
        return set()
    minhas = _chaves(user.operacoes)
    vinculos = repository.operacoes_dos_usuarios(ids)
    return {i for i in ids if vinculos.get(i) and not (_chaves(vinculos[i]) & minhas)}


def exigir_destinatarios(repository, user, *, ids_usuarios=(), operacoes=()) -> None:
    if not usuario_restrito(user):
        return
    if _chaves(operacoes) - _chaves(user.operacoes):
        _negar("Você só pode atribuir treinamentos às suas operações.")
    if usuarios_fora_do_escopo(repository, user, ids_usuarios):
        _negar("Há participantes de uma operação fora do seu escopo de acesso.")


def exigir_treinamento_com_candidato(user) -> None:
    """Pôr candidato em treinamento é recrutamento E treinamento. Com a área Treinamentos desligada, vale só o recrutamento."""
    if area_ativa(TREINAMENTOS) and not user.has_permission("treinamentos.editar"):
        _negar("Seu perfil não pode alterar treinamentos.")


def exigir_atribuicoes_no_escopo(repository, user, ids_onboarding) -> None:
    """Confere TODAS antes de gravar qualquer uma. Linha de candidato exige `onboarding.editar`. Quem foi designado
    ministrante POR OUTRA PESSOA segue podendo aplicar àquela linha, mesmo sendo o participante de outra operação."""
    alvos = repository.alvos_das_atribuicoes([int(i) for i in ids_onboarding if i])
    if any(a.get("id_registro") is not None for a in alvos) and not user.has_permission("onboarding.editar"):
        _negar("Seu perfil não pode alterar treinamentos de candidatos de processo seletivo.")
    if not usuario_restrito(user):
        return
    for trilha_id in {int(a["trilha_id"]) for a in alvos}:
        exigir_trilha_no_escopo(repository, user, trilha_id)
    login = normalize_text(user.username).lower()
    de_fora = [
        int(a["id_usuario"])
        for a in alvos
        if a.get("id_usuario")
        and not (_eh_ministrante(user, a) and normalize_text(a.get("iniciado_por")).lower() != login)
    ]
    if usuarios_fora_do_escopo(repository, user, de_fora):
        _negar("Há participantes de uma operação fora do seu escopo de acesso.")


def exigir_conteudo(repository, user, id_trilha) -> None:
    """Conteúdo do treinamento. Quem só tem "criar" completa apenas o que ele mesmo criou.
    `id_trilha` é uma função: só consulta o banco quando há algo a conferir."""
    so_cria = not _tem(user, EDITAR)
    if not so_cria and not usuario_restrito(user):
        return
    trilha = repository.get_onboarding_trilha(id_trilha())
    exigir_trilha_visivel(repository, user, trilha)
    if so_cria and normalize_text(trilha.get("criado_por")).lower() != normalize_text(user.username).lower():
        _negar("Você só pode alterar os treinamentos que criou.")


def exigir_anexo(repository, user, anexo: dict) -> None:
    """Abrir um anexo. Liberado: como antes. Sem liberação: quem cria/edita; e, só no módulo "Apenas documento
    complementar" (o documento É o conteúdo), quem vê/aplica o treinamento ou é ministrante dele (nunca o Operador).
    Sem liberação, sempre dentro do escopo de operação."""
    if anexo.get("permite_download"):
        return
    id_trilha = anexo["trilha_id"]
    if not _tem(user, CONTEUDO) and not (
        not _eh_operador(user)
        and anexo.get("trilha_item_id")
        and any(
            item.get("id_item") == anexo["trilha_item_id"] and item.get("apenas_documento")
            for item in repository.get_onboarding_trilha(id_trilha).get("itens") or []
        )
        and (_tem(user, GESTAO_TREINAMENTOS) or any(_eh_ministrante(user, a) for a in repository.ministrantes_da_trilha(id_trilha)))
    ):
        _negar("Download deste documento não está liberado.")
    exigir_trilha_no_escopo(repository, user, id_trilha)

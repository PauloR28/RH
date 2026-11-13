"""Regras puras do Chat interno, Etapa 1 (13/nov/2026) — sem banco, testáveis isoladamente.

Quem vê um canal (todas as condições, checadas no servidor):
  1. tem `chat.usar` (já filtrada por módulo desativado e, com a regra única ligada, pelas exceções);
  2. a Unidade do canal está no escopo: Administrador e Gestor veem todas as Unidades ativas (mesma regra dos Chamados);
     os demais só as Unidades a que estão vinculados em `usuarios_operacoes` (sem vínculo = nenhum canal);
  3. a função "chat" está ligada no módulo da Unidade e na própria Unidade (desligado vence permissão pessoal);
  4. o canal está ativo.
Quem envia: quem vê E (canal `conversa` sem lista, ou o perfil da pessoa está em `quem_envia`).
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from typing import Any

from ..rbac import ROLE_ADMIN, ROLE_MANAGER

PERMISSAO_USAR = "chat.usar"
CANAL_PADRAO = "Geral"
PERMISSAO_ADMINISTRAR = "chat.administrar"
FUNCAO_CHAT = "chat"
PERFIS_GLOBAIS = frozenset({ROLE_ADMIN, ROLE_MANAGER})
LIMITE_TEXTO = 4000
TAMANHO_PAGINA = 50
TAMANHO_CITACAO = 140


class TextoInvalido(ValueError):
    """Mensagem vazia ou acima do limite."""


def escopo_global(perfil: str | None) -> bool:
    return str(perfil or "") in PERFIS_GLOBAIS


def unidades_visiveis(perfil: str | None, vinculos: Iterable[str], ativas: Iterable[str]) -> list[str]:
    """Unidades cujos canais a pessoa pode ver (antes da camada função). Ordem = a de `ativas`."""
    ativas_lista = [str(u).strip() for u in ativas if str(u or "").strip()]
    if escopo_global(perfil):
        return ativas_lista
    meus = {str(u).strip() for u in vinculos if str(u or "").strip()}
    return [u for u in ativas_lista if u in meus]


def perfis_que_enviam(quem_envia: Any) -> frozenset[str] | None:
    """`quem_envia` do banco (JSON) -> conjunto de perfis, ou None = todos. JSON inválido = ninguém (falha fechada)."""
    if quem_envia is None:
        return None
    if isinstance(quem_envia, (list, tuple, set, frozenset)):
        return frozenset(str(p).strip() for p in quem_envia if str(p or "").strip())
    texto = str(quem_envia).strip()
    if not texto:
        return None
    try:
        valor = json.loads(texto)
    except ValueError:
        return frozenset()
    if not isinstance(valor, list):
        return frozenset()
    return frozenset(str(p).strip() for p in valor if str(p or "").strip())


def pode_enviar(perfil: str | None, canal: dict) -> bool:
    """O perfil escreve neste canal? (A visibilidade já foi conferida antes.)"""
    if not canal.get("ativo", True):
        return False
    perfis = perfis_que_enviam(canal.get("quem_envia"))
    if perfis is None:
        return str(canal.get("tipo") or "conversa") == "conversa"
    return str(perfil or "") in perfis


def normalizar_texto(texto: Any) -> str:
    """Tira espaços das pontas, padroniza a quebra de linha e recusa vazio ou acima de 4000 caracteres."""
    limpo = str(texto or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not limpo:
        raise TextoInvalido("Escreva uma mensagem antes de enviar.")
    if len(limpo) > LIMITE_TEXTO:
        raise TextoInvalido(f"A mensagem passou de {LIMITE_TEXTO} caracteres.")
    return limpo


def limite_pagina(valor: Any) -> int:
    try:
        numero = int(valor)
    except (TypeError, ValueError):
        return TAMANHO_PAGINA
    return max(1, min(TAMANHO_PAGINA, numero))


def citacao(texto: Any) -> str:
    """Trecho curto da mensagem respondida (uma linha)."""
    linha = " ".join(str(texto or "").split())
    return linha if len(linha) <= TAMANHO_CITACAO else linha[: TAMANHO_CITACAO - 1].rstrip() + "…"


def iniciais(nome: Any) -> str:
    partes = [p for p in str(nome or "").split() if p]
    if not partes:
        return "?"
    if len(partes) == 1:
        return partes[0][:2].upper()
    return (partes[0][0] + partes[-1][0]).upper()

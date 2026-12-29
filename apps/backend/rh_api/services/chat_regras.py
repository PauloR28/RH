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
from typing import Any, NamedTuple

from ..rbac import ROLE_ADMIN, ROLE_MANAGER

PERMISSAO_USAR = "chat.usar"
CANAL_PADRAO = "Geral"
PERMISSAO_ADMINISTRAR = "chat.administrar"
PERMISSAO_CRIAR_CANAL = "chat.canais.criar"
PERMISSAO_CANAIS_PROPRIOS = "chat.canais.proprios"
PERMISSAO_EXPORTAR = "chat.exportar"
PERMISSAO_MODERAR = "chat.moderar"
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


class Quem(NamedTuple):
    """Quem está lendo: id da pessoa e id da equipe dela (V095: o canal também pode escolher pessoas e equipes)."""

    id: int | None = None
    equipe: int | None = None


def _escolhidos(canal: dict, papel: str) -> tuple[frozenset[int], frozenset[int]]:
    """(pessoas, equipes) escolhidas para "ve" ou "envia", como o repositório anexou em `canal["acesso"]` (vazio se não houver)."""
    a = (canal.get("acesso") or {}).get(papel) or {}
    return frozenset(a.get("pessoas") or ()), frozenset(a.get("equipes") or ())


def _por_pessoa_ou_equipe(canal: dict, papel: str, quem: Quem | None) -> bool:
    if quem is None:
        return False
    pessoas, equipes = _escolhidos(canal, papel)
    return (quem.id is not None and int(quem.id) in pessoas) or (quem.equipe is not None and int(quem.equipe) in equipes)


def pode_enviar(perfil: str | None, canal: dict, quem: Quem | None = None) -> bool:
    """A pessoa escreve neste canal? Precisa ver o canal; quem vê e não está em `quem_envia` (cargo, pessoa ou equipe) só lê."""
    if not canal.get("ativo", True) or canal.get("arquivado_em") is not None or canal.get("fechado_em") is not None:
        return False
    if not ve_o_canal(perfil, canal, quem):
        return False
    perfis = perfis_que_enviam(canal.get("quem_envia"))
    if perfis is None:
        return str(canal.get("tipo") or "conversa") in ("conversa", "direta")
    return str(perfil or "") in perfis or _por_pessoa_ou_equipe(canal, "envia", quem)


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


# ------------------------------------------------------------------ Etapa 2: canais configuráveis e edição
PRAZO_EDICAO_MINUTOS = 15  # só o autor edita, até 15 minutos depois de enviar (conferido no relógio do banco)
LIMITE_NOME_CANAL = 80


class ConfigInvalida(ValueError):
    """Configuração de canal recusada (mensagem pronta para a tela)."""


def perfis_que_veem(quem_ve: Any) -> frozenset[str] | None:
    """`quem_ve` do banco (JSON) -> perfis que veem o canal, ou None = todos da Unidade. Inválido = ninguém."""
    return perfis_que_enviam(quem_ve)


def ve_o_canal(perfil: str | None, canal: dict, quem: Quem | None = None) -> bool:
    """Vê quem é de um dos cargos escolhidos, foi escolhido pelo nome ou está numa das equipes escolhidas (qualquer um dos três)."""
    perfis = perfis_que_veem(canal.get("quem_ve"))
    return perfis is None or str(perfil or "") in perfis or _por_pessoa_ou_equipe(canal, "ve", quem)


def criou_o_canal(id_usuario: Any, canal: dict) -> bool:
    """Dono = quem criou, pelo id (login pode mudar). Canal sem id gravado (anterior à V089) e o Geral não têm dono."""
    criador = canal.get("criado_por_id")
    return bool(id_usuario) and criador is not None and not canal.get("padrao") and int(criador) == int(id_usuario)


def json_perfis(perfis: frozenset[str] | None) -> str | None:
    return None if perfis is None else json.dumps(sorted(perfis), ensure_ascii=True)


def _lista_de_ids(valor: Any, campo: str) -> frozenset[int]:
    if valor is None:
        return frozenset()
    if not isinstance(valor, (list, tuple, set, frozenset)):
        raise ConfigInvalida(f"{campo}: informe uma lista de números.")
    try:
        return frozenset(int(x) for x in valor)
    except (TypeError, ValueError) as exc:
        raise ConfigInvalida(f"{campo}: lista inválida.") from exc


def _lista_de_perfis(valor: Any, campo: str, validos: frozenset[str], *, vazio_ok: bool = False) -> frozenset[str] | None:
    if valor is None:
        return None
    if not isinstance(valor, (list, tuple, set, frozenset)):
        raise ConfigInvalida(f"{campo}: informe uma lista de perfis ou deixe vazio para todos.")
    perfis = frozenset(str(p).strip() for p in valor if str(p or "").strip())
    if not perfis and not vazio_ok:
        raise ConfigInvalida(f"{campo}: escolha ao menos um perfil, ou deixe 'todos'.")
    desconhecidos = sorted(perfis - validos)
    if desconhecidos:
        raise ConfigInvalida(f"{campo}: perfil desconhecido ({', '.join(desconhecidos)}).")
    return perfis


def validar_canal(dados: dict, *, perfis_validos: Iterable[str], padrao: bool = False) -> dict:
    """Confere e normaliza nome, tipo, quem vê, quem envia e se permite anexos. Desde 13/dez/2026 o canal Geral (padrao)
    também pode ser editado por quem administra o Chat (mesmas regras dos outros canais); só não pode ser arquivado e
    "Geral" segue como nome reservado para canais comuns (o Geral da Unidade é reconhecido por `padrao`, não pelo nome)."""
    validos = frozenset(str(p) for p in perfis_validos)
    nome = " ".join(str(dados.get("nome") or "").split())
    tipo = str(dados.get("tipo") or "conversa").strip()
    ve_pessoas, ve_equipes = _lista_de_ids(dados.get("ve_pessoas"), "Pessoas que veem"), _lista_de_ids(dados.get("ve_equipes"), "Equipes que veem")
    envia_pessoas, envia_equipes = _lista_de_ids(dados.get("envia_pessoas"), "Pessoas que enviam"), _lista_de_ids(dados.get("envia_equipes"), "Equipes que enviam")
    quem_ve = _lista_de_perfis(dados.get("quem_ve"), "Quem vê o canal", validos, vazio_ok=bool(ve_pessoas or ve_equipes))
    quem_envia = _lista_de_perfis(dados.get("quem_envia"), "Quem envia", validos, vazio_ok=bool(envia_pessoas or envia_equipes))
    if quem_ve is None and (ve_pessoas or ve_equipes):
        raise ConfigInvalida("Quem vê o canal: para escolher pessoas ou equipes, use \"Só quem eu escolher\".")
    if quem_envia is None and (envia_pessoas or envia_equipes):
        raise ConfigInvalida("Quem envia: para escolher pessoas ou equipes, use \"Só quem eu escolher\".")
    permite_anexos = dados.get("permite_anexos", True)
    if not isinstance(permite_anexos, bool):
        raise ConfigInvalida("Permitir anexos: informe sim ou não.")
    if not nome:
        raise ConfigInvalida("Dê um nome ao canal.")
    if len(nome) > LIMITE_NOME_CANAL:
        raise ConfigInvalida(f"O nome do canal vai até {LIMITE_NOME_CANAL} caracteres.")
    if nome.casefold() == CANAL_PADRAO.casefold() and not padrao:
        raise ConfigInvalida("'Geral' é o nome do canal de todos da Unidade. Escolha outro nome.")
    if tipo not in ("conversa", "comunicados"):
        raise ConfigInvalida("Tipo de canal inválido.")
    if tipo == "comunicados" and quem_envia is None:
        raise ConfigInvalida("Canal de comunicados precisa dizer quem envia.")
    if quem_ve is not None and not (quem_ve or ve_pessoas or ve_equipes):
        raise ConfigInvalida("Quem vê o canal: escolha ao menos uma pessoa, um cargo ou uma equipe, ou deixe 'todos'.")
    if quem_envia is not None and not (quem_envia or envia_pessoas or envia_equipes):
        raise ConfigInvalida("Quem envia: escolha ao menos uma pessoa, um cargo ou uma equipe.")
    # Só cargos dos dois lados: dá para conferir aqui. Com pessoas ou equipes, o repositório confere pessoa a pessoa.
    so_cargos = not (ve_pessoas or ve_equipes or envia_pessoas or envia_equipes)
    if so_cargos and quem_ve is not None and quem_envia is not None and not quem_envia <= quem_ve:
        raise ConfigInvalida("Quem envia precisa estar entre quem vê o canal.")
    return {"nome": nome, "tipo": tipo, "quem_ve": quem_ve, "quem_envia": quem_envia, "permite_anexos": permite_anexos,
            "ve_pessoas": ve_pessoas, "ve_equipes": ve_equipes, "envia_pessoas": envia_pessoas, "envia_equipes": envia_equipes}


# ------------------------------------------------------------------ Etapa 4: conversa direta (DM)
REGRA_DM_PADRAO = "so_supervisor"
REGRAS_DM = ("so_supervisor", "especificas", "livre", "desligada")
# "Supervisor e coordenação" da Unidade na regra so_supervisor: conversam entre si e com a própria equipe.
PERFIS_LIDERANCA = frozenset({"supervisor", "gestor", "control_desk"})


# Ícone do Chat no topo (13/dez/2026, escolha do Administrador por Unidade). Só nomes do catálogo Phosphor do Conecta.
ICONE_CHAT_PADRAO = "chat-circle"
ICONES_CHAT = ("chat-circle", "chat-text", "headset", "megaphone", "smiley", "paper-plane-tilt", "lightning", "star")


def icone_chat_valido(icone: Any) -> str:
    valor = str(icone or "").strip()
    if valor not in ICONES_CHAT:
        raise ConfigInvalida("Ícone do Chat inválido.")
    return valor


def regra_dm_valida(regra: Any) -> str:
    valor = str(regra or "").strip()
    if valor not in REGRAS_DM:
        raise ConfigInvalida("Regra de conversa direta inválida (especificas, livre ou desligada).")
    return "especificas" if valor == "so_supervisor" else valor


def dm_habilitados_validos(pessoas: Any, perfis: Any) -> tuple[list[int], list[str]]:
    """Pessoas (ids) e cargos (chaves) escolhidos na regra "Pessoas específicas": sem repetição, sem vazios."""
    try:
        ids = sorted({int(p) for p in (pessoas or [])})
    except (TypeError, ValueError) as exc:
        raise ConfigInvalida("Pessoa inválida na regra de conversa direta.") from exc
    chaves = sorted({str(p).strip() for p in (perfis or []) if str(p or "").strip()})
    return ids, chaves


def dm_permitida(regra: str, a: dict, b: dict, supervisores_de: dict[int, set[int]],
                 habilitados: dict[str, set] | None = None) -> bool:
    """A pessoa `a` pode conversar em DM com `b` nesta Unidade? `a`/`b` = {id, perfil}. `supervisores_de` = operador ->
    supervisores (dbo.usuarios_supervisores). A regra é simétrica: se `a` pode com `b`, `b` pode com `a`.

      * livre: quaisquer 2 pessoas da Unidade;
      * desligada: ninguém;
      * so_supervisor (padrão): operador (e demais perfis) só com o(s) supervisor(es) dele; supervisor/coordenação
        (PERFIS_LIDERANCA) com a própria equipe e entre si;
      * especificas: a regra do supervisor (acima) e, a mais, as pessoas e os cargos escolhidos (`habilitados` =
        {"pessoas": ids, "perfis": chaves}) conversam com qualquer pessoa da Unidade (ex.: BKO). Sem ninguém escolhido
        é exatamente o so_supervisor."""
    if int(a["id"]) == int(b["id"]) or regra == "desligada":
        return False
    if regra == "livre":
        return True
    if habilitados and (_habilitado(a, habilitados) or _habilitado(b, habilitados)):
        return True
    if str(a.get("perfil") or "") in PERFIS_LIDERANCA and str(b.get("perfil") or "") in PERFIS_LIDERANCA:
        return True
    ia, ib = int(a["id"]), int(b["id"])
    return ib in supervisores_de.get(ia, set()) or ia in supervisores_de.get(ib, set())


def _habilitado(p: dict, habilitados: dict[str, set]) -> bool:
    return int(p["id"]) in habilitados.get("pessoas", ()) or str(p.get("perfil") or "") in habilitados.get("perfis", ())


def nome_dm(id_a: int, id_b: int) -> str:
    """Nome interno da DM (único por par e Unidade pela UQ de chat_canais); a tela mostra o nome da outra pessoa."""
    menor, maior = sorted((int(id_a), int(id_b)))
    return f"dm:{menor}:{maior}"

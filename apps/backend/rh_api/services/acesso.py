"""Ponto ÚNICO de decisão de acesso por módulo (modularização, Etapa 3).

Responde: "este usuário enxerga/pode usar este módulo e esta permissão?". Rotas (via `dependencies.get_current_user`)
e frontend (via `GET /core/acesso`) consultam só este serviço. O backend garante; o frontend apenas esconde.

Regras (PLANO.md §2.3 e §3):
  * Módulo visível = módulo ativo E o perfil tem >= 1 permissão que "abre" o módulo (`permissoes.abre_modulo`).
    O `core` é sempre ativo e nunca aparece como módulo no seletor.
  * Módulo desativado => as permissões que ele possui (`permissoes.modulo_dono`) deixam de valer NO PEDIDO (sem relogin).
  * `core` e `tecnologia` são protegidos: nunca desativáveis (evita trancar todos para fora).
  * Falha ao ler o estado (tabelas ainda não migradas, banco indisponível) = defaults do catálogo em código, tudo ativo.
    A checagem de permissão em si continua valendo; só a camada nova de módulo é que "falha aberta".
"""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass, field
from typing import Callable, Iterable

from ..areas import CURRICULOS, PROCESSOS, PROVAS, SUPORTE_TI, TREINAMENTOS, area_ativa, areas_inativas, funcao_disponivel
from ..modulos_catalogo import (
    ABRE_MODULO_PADRAO,
    FUNCOES_DESLIGADAS_POR_PADRAO_NA_UNIDADE,
    FUNCOES_PADRAO_ATIVAS,
    FUNCOES_POR_MODULO,
    FUNCOES_POR_OPERACAO,
    MODULO_CORE,
    MODULO_DONO_DA_FUNCAO,
    MODULO_OPERACAO,
    MODULO_TECNOLOGIA,
    MODULOS_PADRAO,
    MODULOS_PROTEGIDOS,
    MODULOS_VALIDOS,
    OPERACAO_TI,
    SESSAO_DA_FUNCAO,
    modulo_dono_padrao,
)

logger = logging.getLogger(__name__)

_TTL_SEGUNDOS = 15.0
_TTL_FALHA_SEGUNDOS = 5.0


@dataclass(frozen=True)
class EstadoModulos:
    """Fotografia do registro de módulos e do dono de cada permissão."""

    ativos: frozenset[str] = frozenset(chave for chave, *_ in MODULOS_PADRAO)
    nomes: dict[str, str] = field(default_factory=lambda: {c: n for c, n, _o, _p in MODULOS_PADRAO})
    ordem: dict[str, int] = field(default_factory=lambda: {c: o for c, _n, o, _p in MODULOS_PADRAO})
    donos: dict[str, str] = field(default_factory=dict)  # permissão -> módulo (só as que o banco definiu)
    abre: dict[str, bool] = field(default_factory=dict)  # permissão -> abre o módulo dono (só as que o banco definiu)
    # módulo -> funções (grupos do menu) que ele exibe. Só visibilidade: as permissões continuam valendo como antes.
    funcoes: dict[str, frozenset[str]] = field(default_factory=lambda: dict(FUNCOES_PADRAO_ATIVAS))
    # operação -> funções da Operação desligadas só nela (V069, item 16). Sem linha = segue `funcoes`.
    desligadas_operacao: dict[str, frozenset[str]] = field(default_factory=dict)
    # operação -> funções que começam desligadas (FUNCOES_DESLIGADAS_POR_PADRAO_NA_UNIDADE, ex.: chat) e foram LIGADAS nela.
    ligadas_operacao: dict[str, frozenset[str]] = field(default_factory=dict)
    de_banco: bool = False


_lock = threading.Lock()
_cache: tuple[float, EstadoModulos] | None = None
_carregador: Callable[[], EstadoModulos] | None = None  # injetável nos testes


def _carregar_do_banco() -> EstadoModulos:
    from ..config import get_settings
    from ..db import get_connection

    conn = get_connection(get_settings(), autocommit=True)
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT chave, nome, ordem, ativo FROM dbo.modulos_sistema")
        linhas = cursor.fetchall()
        cursor.execute("SELECT chave, modulo_dono, abre_modulo FROM dbo.permissoes WHERE modulo_dono IS NOT NULL")
        permissoes = cursor.fetchall()
    finally:
        conn.close()
    base = EstadoModulos()
    nomes, ordem = dict(base.nomes), dict(base.ordem)
    ativos = set(base.ativos)
    for chave, nome, ordem_linha, ativo in linhas:
        chave = str(chave)
        if chave not in MODULOS_VALIDOS:
            continue
        nomes[chave], ordem[chave] = str(nome), int(ordem_linha or 0)
        if not ativo:
            ativos.discard(chave)
    donos = {str(c): str(d) for c, d, _a in permissoes if str(d) in MODULOS_VALIDOS}
    abre = {str(c): bool(a) for c, d, a in permissoes if str(d) in MODULOS_VALIDOS}
    desligadas, ligadas = _carregar_funcoes_por_operacao()
    return EstadoModulos(ativos=frozenset(ativos | MODULOS_PROTEGIDOS), nomes=nomes, ordem=ordem, donos=donos, abre=abre,
                         funcoes=_carregar_funcoes(), desligadas_operacao=desligadas, ligadas_operacao=ligadas, de_banco=True)


def _carregar_funcoes_por_operacao() -> tuple[dict[str, frozenset[str]], dict[str, frozenset[str]]]:
    """(desligadas, ligadas) por operação (V069). As ligadas só importam para as funções que começam desligadas (chat).
    Tabela ausente/ilegível = nenhuma linha: as funções comuns seguem a tela Módulos e as que começam desligadas ficam desligadas."""
    from ..config import get_settings
    from ..db import get_connection

    try:
        conn = get_connection(get_settings(), autocommit=True)
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT operacao, funcao, ativo FROM dbo.operacoes_modulos")
            linhas = cursor.fetchall()
        finally:
            conn.close()
    except Exception as exc:  # noqa: BLE001 - V069 ainda não aplicada
        logger.info("Módulos por operação indisponíveis (%s); todas as operações seguem a tela Módulos.", exc)
        return {}, {}
    desligadas: dict[str, set[str]] = {}
    ligadas: dict[str, set[str]] = {}
    for operacao, funcao, ativo in linhas:
        funcao = str(funcao)
        if funcao not in FUNCOES_POR_OPERACAO:
            continue
        if not ativo:
            desligadas.setdefault(str(operacao).strip(), set()).add(funcao)
        elif funcao in FUNCOES_DESLIGADAS_POR_PADRAO_NA_UNIDADE:
            ligadas.setdefault(str(operacao).strip(), set()).add(funcao)
    return ({op: frozenset(f) for op, f in desligadas.items()}, {op: frozenset(f) for op, f in ligadas.items()})


def _carregar_funcoes() -> dict[str, frozenset[str]]:
    """Funções que cada módulo exibe (V062). Tabela ausente/ilegível = padrão do catálogo (o menu de antes)."""
    from ..config import get_settings
    from ..db import get_connection

    ativas = {modulo: set(funcoes) for modulo, funcoes in FUNCOES_PADRAO_ATIVAS.items()}
    try:
        conn = get_connection(get_settings(), autocommit=True)
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT modulo, funcao, ativo FROM dbo.modulos_funcoes")
            linhas = cursor.fetchall()
        finally:
            conn.close()
    except Exception as exc:  # noqa: BLE001 - V062 ainda não aplicada
        logger.info("Funções por módulo indisponíveis (%s); usando o padrão do catálogo.", exc)
        return {modulo: frozenset(funcoes) for modulo, funcoes in ativas.items()}
    for modulo, funcao, ativo in linhas:
        modulo, funcao = str(modulo), str(funcao)
        if funcao not in FUNCOES_POR_MODULO.get(modulo, ()):
            continue
        (ativas.setdefault(modulo, set()).add if ativo else ativas.setdefault(modulo, set()).discard)(funcao)
    return {modulo: frozenset(funcoes) for modulo, funcoes in ativas.items()}


def estado() -> EstadoModulos:
    global _cache
    agora = time.monotonic()
    atual = _cache
    if atual is not None and atual[0] > agora:
        return atual[1]
    with _lock:
        atual = _cache
        if atual is not None and atual[0] > agora:
            return atual[1]
        try:
            carregado = (_carregador or _carregar_do_banco)()
            _cache = (agora + _TTL_SEGUNDOS, carregado)
        except Exception as exc:  # noqa: BLE001 - qualquer falha de leitura cai nos defaults do catálogo
            logger.warning("Estado de módulos indisponível (%s); usando padrões do catálogo (tudo ativo).", exc)
            carregado = EstadoModulos()
            _cache = (agora + _TTL_FALHA_SEGUNDOS, carregado)
        return carregado


def invalidar_cache() -> None:
    """Chamar após qualquer escrita em módulos/donos: o próximo pedido relê o banco."""
    global _cache
    with _lock:
        _cache = None


def definir_carregador(carregador: Callable[[], EstadoModulos] | None) -> None:
    """Só para testes: substitui a leitura do banco."""
    global _carregador
    _carregador = carregador
    invalidar_cache()


# ---------------------------------------------------------------- consultas
def modulo_ativo(modulo: str) -> bool:
    return modulo in MODULOS_PROTEGIDOS or modulo in estado().ativos


def funcoes_ativas(modulo: str) -> list[str]:
    """Funções (grupos do menu) que o módulo exibe, na ordem do catálogo."""
    ligadas = estado().funcoes.get(modulo, frozenset())
    # Função de área inativa nunca aparece ligada, mesmo que o banco a tenha como ativa. Idem função cujo módulo dono
    # está desativado (ex.: RH desligado => Currículos, Processos, Provas, Gestão e Drive somem também da Operação).
    return [f for f in FUNCOES_POR_MODULO.get(modulo, ()) if f in ligadas and funcao_disponivel(f) and _dono_da_funcao_ativo(f)]


def funcao_ligada_em_algum_modulo(funcao: str) -> bool:
    """Etapa 4 (17/nov/2026): função desligada em TODOS os módulos onde existe fecha para todo mundo, inclusive para quem
    não tem unidade (Admin, Gestor). "Desligado vence permissão pessoal" (decisão do Paulo, 12/nov)."""
    modulos = [m for m, funcoes in FUNCOES_POR_MODULO.items() if funcao in funcoes]
    return not modulos or any(funcao in funcoes_ativas(m) for m in modulos)


def funcao_ligada_na_unidade(funcao: str, unidade: str, modulo_da_unidade: str | None) -> bool:
    """Camada "função" (Etapa 4): a função está ligada no módulo da unidade E na própria unidade?

    * Módulo: só fecha se a função é do catálogo daquele módulo e está desligada lá (`modulos_funcoes`, V062).
    * Unidade: desligada só nela em `operacoes_modulos` (V069, item 16). Sem linha = ligada, exceto as funções que começam
      desligadas (FUNCOES_DESLIGADAS_POR_PADRAO_NA_UNIDADE, ex.: chat): essas só valem na Unidade que as ligou.
    Função fora do catálogo do módulo não é "desligada": a camada simplesmente não se aplica a ela."""
    est = estado()
    if modulo_da_unidade and funcao in FUNCOES_POR_MODULO.get(modulo_da_unidade, ()) and funcao not in est.funcoes.get(modulo_da_unidade, frozenset()):
        return False
    chave = str(unidade or "").strip()
    if funcao in FUNCOES_DESLIGADAS_POR_PADRAO_NA_UNIDADE:
        return funcao in est.ligadas_operacao.get(chave, frozenset())
    return funcao not in est.desligadas_operacao.get(chave, frozenset())


def suporte_ti_ligado() -> bool:
    """A função Suporte TI (chamados) está ligada no módulo Tecnologia (tela Módulos)? Desligada = sistemática de chamados desativada."""
    return "suporte" in estado().funcoes.get(MODULO_TECNOLOGIA, frozenset())


def _dono_da_funcao_ativo(funcao: str) -> bool:
    dono = MODULO_DONO_DA_FUNCAO.get(funcao)
    return dono is None or modulo_ativo(dono)


def funcoes_do_usuario(modulo: str, operacoes: Iterable[str] = ()) -> list[str]:
    """Funções do menu para quem trabalha nas `operacoes` (item 16). Na Operação, uma função some só se estiver desligada
    em TODAS as operações da pessoa. Sem operação (Administrador, Gestor...) vale a tela Módulos. Só visibilidade."""
    globais = funcoes_ativas(modulo)
    ops = {str(o).strip() for o in operacoes if str(o).strip()}
    if modulo != MODULO_OPERACAO or not ops:
        return globais
    est = estado()

    def ligada_em(f: str, op: str) -> bool:
        if f in FUNCOES_DESLIGADAS_POR_PADRAO_NA_UNIDADE:
            return f in est.ligadas_operacao.get(op, frozenset())
        return f not in est.desligadas_operacao.get(op, frozenset())

    return [f for f in globais if f not in FUNCOES_POR_OPERACAO or any(ligada_em(f, op) for op in ops)]


def modulo_da_permissao(chave: str, grupo: str = "") -> str:
    """Dono vigente (banco) com fallback no catálogo em código."""
    dono = estado().donos.get(chave)
    if dono:
        return dono
    if not grupo:
        from ..rbac import PERMISSION_DEFINITIONS

        definicao = PERMISSION_DEFINITIONS.get(chave)
        grupo = definicao.module if definicao else ""
    return modulo_dono_padrao(chave, grupo)


def modulo_aberto_por(chave: str) -> str | None:
    """Módulo que esta permissão abre, ou None."""
    est = estado()
    if chave in est.abre:
        return modulo_da_permissao(chave) if est.abre[chave] else None
    return ABRE_MODULO_PADRAO.get(chave)


# Permissões exclusivas de cada área de RH (por prefixo). `candidatos.` é compartilhada por Processos e CX de Currículos
# (banco de talentos): só deixa de valer quando as DUAS estão inativas.
_PREFIXOS_POR_AREA = {
    PROCESSOS: ("sessao.processos.", "vagas.", "processos.", "entrevistas."),
    PROVAS: ("sessao.provas.", "provas.", "fit_cultural."),
    CURRICULOS: ("sessao.curriculos.",),
    TREINAMENTOS: ("treinamentos.",),
}
_PREFIXOS_COMPARTILHADOS = ("candidatos.",)


def _PREFIXOS_DE_AREAS_INATIVAS() -> tuple[str, ...]:
    inativas = areas_inativas()
    prefixos = [p for area, lista in _PREFIXOS_POR_AREA.items() if area in inativas for p in lista]
    if PROCESSOS in inativas and CURRICULOS in inativas:
        prefixos.extend(_PREFIXOS_COMPARTILHADOS)
    return tuple(prefixos)


def filtrar_permissoes(permissoes: Iterable[str]) -> frozenset[str]:
    """Remove as permissões de módulos desativados. Com todos ativos devolve exatamente o mesmo conjunto."""
    todas = frozenset(permissoes)
    # Suporte TI inativo (fase de teste, ver rh_api/areas.py): as permissões chamados.* deixam de valer, inclusive para abrir o módulo.
    # Idem com a função "Suporte TI" desligada em Tecnologia > Módulos (decisão do Paulo, 15/11/2026: a sistemática de
    # chamados fica desativada pelo próprio Conecta até voltar). Desligada = ninguém abre, atende nem vê chamado, e a
    # permissão "Abrir chamado" deixa de abrir o módulo Tecnologia (o Supervisor não vê mais "Tecnologia" no topo).
    if not area_ativa(SUPORTE_TI) or not suporte_ti_ligado():
        todas = frozenset(p for p in todas if not p.startswith("chamados."))
    # Áreas de RH inativas: as permissões exclusivas delas deixam de valer (o RH que sobra é Gestão/Drive/Calendário/Mural).
    for prefixo in _PREFIXOS_DE_AREAS_INATIVAS():
        todas = frozenset(p for p in todas if not p.startswith(prefixo))
    est = estado()
    inativos = {chave for chave, *_ in MODULOS_PADRAO} - set(est.ativos) - MODULOS_PROTEGIDOS
    if not inativos:
        return todas
    # Chaves de sessão das funções do módulo desativado (Gestão e Drive são do `core` por padrão): também deixam de valer.
    sessoes_desligadas = {SESSAO_DA_FUNCAO[f] for f, dono in MODULO_DONO_DA_FUNCAO.items() if dono in inativos and f in SESSAO_DA_FUNCAO}
    return frozenset(p for p in todas if modulo_da_permissao(p) not in inativos and p not in sessoes_desligadas)


# Função do menu (Administração > Módulos) a que cada permissão que ABRE módulo pertence. Permissão sem função (ex.:
# configuracoes.visualizar = Administração) abre o módulo sempre.
_FUNCAO_DA_PERMISSAO = {
    "sessao.curriculos.acessar": "cx-curriculos",
    "sessao.processos.acessar": "processos",
    "sessao.provas.acessar": "provas",
    "sessao.monitoria.acessar": "monitoria",
    "sessao.wfm.acessar": "wfm",
    "chamados.abrir": "suporte",
    "chamados.atender": "suporte",
}


def _abre_com_funcao_ligada(chave: str, modulo: str) -> bool:
    """Decisão do Paulo (10/11/2026): o módulo some do seletor quando nenhuma função dele está ligada. Uma permissão ligada
    a uma função (ex.: chamados.abrir -> Suporte TI) só abre o módulo se essa função estiver ligada nele."""
    funcao = _FUNCAO_DA_PERMISSAO.get(chave)
    if not funcao or funcao not in FUNCOES_POR_MODULO.get(modulo, ()):
        return True
    return funcao in funcoes_ativas(modulo)


def modulos_visiveis(permissoes: Iterable[str], extras: Iterable[str] = (), retirados: Iterable[str] = ()) -> list[str]:
    """Módulos (exceto core) que o conjunto de permissões abre MAIS os liberados para o perfil/usuário em Tecnologia
    (`extras`, V060), apenas módulos ativos, na ordem de exibição. Liberar um módulo só o torna visível: as telas dentro dele
    continuam dependendo das permissões do perfil. Permissão ligada a uma função desligada no módulo não o abre.
    `retirados` (exceção 'retirar' do perfil ou da pessoa, 16/nov/2026) some mesmo que as permissões o abram."""
    est = estado()
    abertos = {
        m for p in permissoes
        if (m := modulo_aberto_por(p)) and m != MODULO_CORE and modulo_ativo(m) and _abre_com_funcao_ligada(p, m)
    }
    abertos |= {m for m in extras if m in MODULOS_VALIDOS and m != MODULO_CORE and modulo_ativo(m)}
    abertos -= set(retirados)
    return sorted(abertos, key=lambda m: (est.ordem.get(m, 99), m))


def modulos_liberados(id_usuario: int | None, perfil: str | None) -> frozenset[str]:
    """Módulos liberados por perfil ou usuário (tabelas da V060), lidos do cache de acessos (Etapa 2): sem ida ao banco
    a cada `/me`. Falha de leitura ou migration ausente = nenhum extra."""
    if not id_usuario and not perfil:
        return frozenset()
    from . import acesso_cache

    return frozenset(m for m in acesso_cache.modulos_liberados(id_usuario, perfil) if m in MODULOS_VALIDOS)


def modulos_retirados(id_usuario: int | None, perfil: str | None) -> frozenset[str]:
    """Módulos tirados do perfil ou da pessoa (exceção 'retirar'). Base da Tecnologia nunca é tirada de quem a administra
    por `configuracoes.visualizar`: isso é decidido na gravação (modulos_pessoa), aqui só se lê."""
    if not id_usuario and not perfil:
        return frozenset()
    from . import acesso_cache

    return frozenset(m for m in acesso_cache.modulos_retirados(id_usuario, perfil) if m in MODULOS_VALIDOS)


def pode(permissoes: Iterable[str], permissao: str) -> bool:
    """Permissão concedida E módulo dono ativo."""
    return permissao in permissoes and modulo_ativo(modulo_da_permissao(permissao))


def modulo_padrao(visiveis: list[str], efetivas: Iterable[str], extras: Iterable[str] = ()) -> str:
    """Módulo em que a pessoa entra ao fazer login. Decisão do Paulo (15/11/2026): quem administra a Tecnologia (abre o
    módulo por `configuracoes.visualizar` ou o tem liberado no perfil/usuário) começa nela, mesmo vendo RH e Operação.
    Quem só abre chamados (ex.: Supervisor) não: a Tecnologia não é o trabalho dessa pessoa. Demais: o primeiro na ordem."""
    if not visiveis:
        return MODULO_CORE
    if MODULO_TECNOLOGIA in visiveis and ("configuracoes.visualizar" in set(efetivas) or MODULO_TECNOLOGIA in set(extras)):
        return MODULO_TECNOLOGIA
    return visiveis[0]


def descrever(permissoes: Iterable[str], extras: Iterable[str] = (), operacoes: Iterable[str] = (), retirados: Iterable[str] = ()) -> dict:
    """Payload de `GET /core/acesso`: módulos, padrão e permissões efetivas (já sem as de módulos desativados)."""
    efetivas = filtrar_permissoes(permissoes)
    est = estado()
    visiveis = modulos_visiveis(efetivas, extras, retirados)
    modulos = [
        {
            "chave": chave,
            "nome": est.nomes.get(chave, nome),
            "ativo": modulo_ativo(chave),
            "protegido": chave in MODULOS_PROTEGIDOS,
            "visivel": chave in visiveis,
        }
        for chave, nome, _o, _p in sorted(MODULOS_PADRAO, key=lambda m: est.ordem.get(m[0], m[2]))
        if chave != MODULO_CORE
    ]
    return {
        "modulos": modulos,
        "modulo_padrao": modulo_padrao(visiveis, efetivas, extras),
        "operacao_ti": OPERACAO_TI,
        "permissoes": sorted(efetivas),
        "funcoes": {modulo: funcoes_do_usuario(modulo, operacoes) for modulo in FUNCOES_POR_MODULO},
        "areas_inativas": sorted(areas_inativas()),
    }


# ---------------------------------------------------------------- liberação do WFM (fase de teste)
# Substitui a leitura da variável de ambiente na importação (rbac.py). Valor em `dbo.parametros_sistema`, categoria
# `sistema_interno` (a tela de parâmetros esconde e não deixa editar), alterado pelo botão de Tecnologia com auditoria.
# Enquanto a mudança não for validada em homologação, a variável de ambiente, se DEFINIDA (mesmo vazia), prevalece.
# Para remover o fallback: apagar RH_WFM_LIBERAR_PARTICIPANTES do .env e reiniciar; depois, num commit à parte, apagar
# o ramo `os.environ` de `_ler_ambiente()` (ver HOMOLOGACAO.md).
PARAM_WFM_PARTICIPANTES = "wfm.liberar_participantes"
VAR_AMBIENTE_WFM = "RH_WFM_LIBERAR_PARTICIPANTES"
_VERDADEIROS = {"1", "true", "sim", "yes", "on"}
_TTL_WFM_SEGUNDOS = 5.0

_wfm_cache: tuple[float, bool] | None = None
_wfm_log_emitido = False


def _interpretar(texto: str | None) -> bool:
    return str(texto or "").strip().lower() in _VERDADEIROS


def _ler_ambiente() -> bool | None:
    """None = variável ausente (a configuração do banco decide); valor = variável definida (prevalece)."""
    import os

    bruto = os.environ.get(VAR_AMBIENTE_WFM)
    return None if bruto is None else _interpretar(bruto)


def _ler_banco_wfm(semente: bool) -> bool:
    """Lê a configuração; se a linha não existe, cria com `semente` (valor atual do ambiente) — assim nada muda no dia da
    implantação. INSERT guardado contra requisições simultâneas."""
    from ..config import get_settings
    from ..db import get_connection

    conn = get_connection(get_settings(), autocommit=True)
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT valor FROM dbo.parametros_sistema WHERE chave = ?", (PARAM_WFM_PARTICIPANTES,))
        linha = cursor.fetchone()
        if linha is None:
            cursor.execute(
                """
                IF NOT EXISTS (SELECT 1 FROM dbo.parametros_sistema WITH (UPDLOCK, HOLDLOCK) WHERE chave = ?)
                    INSERT INTO dbo.parametros_sistema (chave, valor, categoria, descricao, mascarado, atualizado_por, criado_em, atualizado_em)
                    VALUES (?, ?, 'sistema_interno', ?, 0, 'sistema', GETDATE(), GETDATE())
                """,
                (
                    PARAM_WFM_PARTICIPANTES,
                    PARAM_WFM_PARTICIPANTES,
                    "1" if semente else "0",
                    "Libera o WFM (Turnos e Plantões) para Operador, Técnico de TI e Qualidade (fase de teste).",
                ),
            )
            cursor.execute("SELECT valor FROM dbo.parametros_sistema WHERE chave = ?", (PARAM_WFM_PARTICIPANTES,))
            linha = cursor.fetchone()
        return _interpretar(linha[0] if linha else None)
    finally:
        conn.close()


def wfm_participantes_liberado() -> bool:
    """O WFM está liberado para Operador/Técnico de TI/Qualidade? (ponto ÚNICO de leitura.)

    Ordem: variável de ambiente (se definida) > banco. Falha ao ler o banco = FECHADO (o desenho de hoje quando a variável
    não existe): é mais seguro não abrir o acesso por engano do que abrir."""
    global _wfm_cache, _wfm_log_emitido
    ambiente = _ler_ambiente()
    if ambiente is not None:
        if not _wfm_log_emitido:
            _wfm_log_emitido = True
            try:
                no_banco = _ler_banco_wfm(ambiente)
            except Exception:  # noqa: BLE001
                no_banco = None
            logger.warning(
                "WFM: %s=%s (variável de ambiente) PREVALECE sobre a configuração do banco (%s). "
                "Remova a variável do ambiente para passar o controle ao botão de Tecnologia.",
                VAR_AMBIENTE_WFM,
                int(ambiente),
                "indisponível" if no_banco is None else int(no_banco),
            )
        return ambiente
    agora = time.monotonic()
    atual = _wfm_cache
    if atual is not None and atual[0] > agora:
        return atual[1]
    try:
        valor = _ler_banco_wfm(False)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Configuração de liberação do WFM indisponível (%s); mantendo FECHADO.", exc)
        _wfm_cache = (agora + _TTL_FALHA_SEGUNDOS, False)
        return False
    _wfm_cache = (agora + _TTL_WFM_SEGUNDOS, valor)
    return valor


def invalidar_cache_wfm() -> None:
    global _wfm_cache
    _wfm_cache = None


def situacao_wfm_participantes() -> dict:
    """Para o botão em Tecnologia: valor efetivo, origem e se o botão pode alterar."""
    ambiente = _ler_ambiente()
    try:
        no_banco: bool | None = _ler_banco_wfm(bool(ambiente))
    except Exception:  # noqa: BLE001
        no_banco = None
    return {
        "liberado": ambiente if ambiente is not None else bool(no_banco),
        "origem": "ambiente" if ambiente is not None else "banco",
        "valor_ambiente": ambiente,
        "valor_banco": no_banco,
        "editavel": ambiente is None and no_banco is not None,
    }


def definir_wfm_participantes(valor: bool, *, autor: str) -> dict:
    """Altera a configuração (botão de Tecnologia). Recusa enquanto a variável de ambiente prevalecer: a mudança não teria efeito."""
    from fastapi import HTTPException, status

    from ..config import get_settings
    from ..db import get_connection

    if _ler_ambiente() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"A liberação está controlada pela variável de ambiente {VAR_AMBIENTE_WFM}. Remova-a do ambiente para usar este botão.",
        )
    anterior = _ler_banco_wfm(False)
    conn = get_connection(get_settings(), autocommit=True)
    try:
        conn.cursor().execute(
            "UPDATE dbo.parametros_sistema SET valor = ?, atualizado_por = ?, atualizado_em = GETDATE() WHERE chave = ?",
            ("1" if valor else "0", autor[:180], PARAM_WFM_PARTICIPANTES),
        )
    finally:
        conn.close()
    invalidar_cache_wfm()
    return {"valor_anterior": anterior, "valor": bool(valor)}

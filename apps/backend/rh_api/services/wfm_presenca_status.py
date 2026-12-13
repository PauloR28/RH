"""Status de presença do WFM: os de sistema (fixos) e os personalizados de cada operação (V078).

Regra (pedido do Paulo, 30/nov/2026):
  * Sistema = os 9 de sempre + TURNOVER (sigla TO, operador desligado) + AFASTAMENTO_INSS (sigla INSS). Não se editam nem se
    excluem pela operação.
  * Personalizado = criado pela operação (permissão `wfm.presenca_status.editar`), com uma CATEGORIA DE CÁLCULO que diz em que
    grupo ele entra nas contas que derivam da presença (ABS do Diário, Painel, relatórios, "X de Y presentes"):
        PRESENTE            conta como presente (e como escalado);
        FALTA               conta como falta (e como escalado);
        JUSTIFICADA         conta como falta justificada (e como escalado);
        AUSENCIA_PLANEJADA  como folga/férias: não é falta e não entra nos escalados;
        FORA_CALCULO        como o Turnover: o dia sai de TODAS as contas (escalados, ABS, totais), igual a operador desativado.
  * Nada do histórico muda: `wfm_presencas.status` guarda o código; a categoria só é lida na hora da conta.

Funções puras (sem banco) para serem testadas sem SQL Server.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date, timedelta
from typing import Any, Iterable, Mapping

TURNOVER = "TURNOVER"
# Texto gravado em wfm_presencas.lancado_por pela presença automática do 1º login (wfm_escala.PRESENCA_AUTOMATICA usa este).
PRESENCA_AUTOMATICA = "Automática (1º login)"
AFASTAMENTO_INSS = "AFASTAMENTO_INSS"

CATEGORIA_PRESENTE = "PRESENTE"
CATEGORIA_FALTA = "FALTA"
CATEGORIA_JUSTIFICADA = "JUSTIFICADA"
CATEGORIA_AUSENCIA_PLANEJADA = "AUSENCIA_PLANEJADA"
CATEGORIA_FORA_CALCULO = "FORA_CALCULO"

CATEGORIAS: dict[str, str] = {
    CATEGORIA_PRESENTE: "Presente (conta como presença)",
    CATEGORIA_FALTA: "Falta",
    CATEGORIA_JUSTIFICADA: "Falta justificada",
    CATEGORIA_AUSENCIA_PLANEJADA: "Ausência planejada (como folga/férias)",
    CATEGORIA_FORA_CALCULO: "Fora do cálculo (como Turnover)",
}

# (código, sigla, rótulo, categoria). Ordem = ordem do menu da grade.
STATUS_SISTEMA: tuple[tuple[str, str, str, str], ...] = (
    ("PRESENTE", "P", "Presente", CATEGORIA_PRESENTE),
    ("FALTA", "F", "Falta", CATEGORIA_FALTA),
    ("FALTA_JUSTIFICADA", "FJ", "Falta justificada", CATEGORIA_JUSTIFICADA),
    ("ATESTADO", "AT", "Atestado", CATEGORIA_JUSTIFICADA),
    ("SERVICO_EXTERNO", "SE", "Serviço Externo", CATEGORIA_PRESENTE),
    ("DAY_OFF", "DO", "Day Off", CATEGORIA_AUSENCIA_PLANEJADA),
    ("FOLGA_COMP_BH", "FB", "Folga Compensação (BH)", CATEGORIA_AUSENCIA_PLANEJADA),
    ("FOLGA", "FL", "Folga", CATEGORIA_AUSENCIA_PLANEJADA),
    ("FERIAS", "FE", "Férias", CATEGORIA_AUSENCIA_PLANEJADA),
    (AFASTAMENTO_INSS, "INSS", "Afastamento INSS", CATEGORIA_AUSENCIA_PLANEJADA),
    (TURNOVER, "TO", "Turnover", CATEGORIA_FORA_CALCULO),
)
CODIGOS_SISTEMA: tuple[str, ...] = tuple(s[0] for s in STATUS_SISTEMA)
SIGLA_SISTEMA: dict[str, str] = {s[0]: s[1] for s in STATUS_SISTEMA}
ROTULO_SISTEMA: dict[str, str] = {s[0]: s[2] for s in STATUS_SISTEMA}
CATEGORIA_SISTEMA: dict[str, str] = {s[0]: s[3] for s in STATUS_SISTEMA}

# Status de sistema que representa cada categoria quando um personalizado entra nas contas antigas (que comparam códigos).
CANONICO_DA_CATEGORIA: dict[str, str] = {
    CATEGORIA_PRESENTE: "PRESENTE",
    CATEGORIA_FALTA: "FALTA",
    CATEGORIA_JUSTIFICADA: "FALTA_JUSTIFICADA",
    CATEGORIA_AUSENCIA_PLANEJADA: "FOLGA",
    CATEGORIA_FORA_CALCULO: TURNOVER,
}
# Códigos (já canônicos) cujo dia sai de toda conta.
FORA_CALCULO_CANONICO = frozenset({TURNOVER})

MAX_CODIGO = 20  # = wfm_presencas.status NVARCHAR(20)
MAX_SIGLA = 4  # cabe na célula da grade (INSS tem 4)
MAX_ROTULO = 60
_CODIGO_VALIDO = re.compile(r"^[A-Z0-9_]{1,20}$")
_SIGLA_VALIDA = re.compile(r"^[A-Z0-9]{1,4}$")


def _sem_acento(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))


def normalizar_codigo(texto: Any) -> str:
    """'Licença maternidade' -> 'LICENCA_MATERNIDADE' (só A-Z, 0-9 e _; no máximo 20)."""
    base = re.sub(r"[^A-Z0-9]+", "_", _sem_acento(str(texto or "")).upper()).strip("_")
    return base[:MAX_CODIGO].strip("_")


def categoria_de(codigo: str, personalizados: Mapping[str, str] | None = None) -> str | None:
    """Categoria de cálculo de um código gravado em wfm_presencas (None = desconhecido; nunca entra em conta)."""
    c = str(codigo or "").strip().upper()
    if c in CATEGORIA_SISTEMA:
        return CATEGORIA_SISTEMA[c]
    return (personalizados or {}).get(c)


def canonico(codigo: str, personalizados: Mapping[str, str] | None = None) -> str:
    """Código que as contas existentes entendem: o de sistema fica como está; o personalizado vira o de sistema da categoria."""
    c = str(codigo or "").strip().upper()
    if c in CATEGORIA_SISTEMA:
        return c
    cat = (personalizados or {}).get(c)
    return CANONICO_DA_CATEGORIA[cat] if cat in CANONICO_DA_CATEGORIA else c


def fora_do_calculo(codigo: str, personalizados: Mapping[str, str] | None = None) -> bool:
    return categoria_de(codigo, personalizados) == CATEGORIA_FORA_CALCULO


def lista_sistema() -> list[dict]:
    return [
        {"codigo": c, "sigla": s, "rotulo": r, "categoria": cat, "sistema": True, "ativo": True, "id_status": None, "em_uso": None}
        for c, s, r, cat in STATUS_SISTEMA
    ]


def validar_personalizado(dados: Mapping[str, Any], *, novo: bool) -> dict:
    """Valida e normaliza o que veio da tela. Lança ValueError com a mensagem para o usuário."""
    sigla = _sem_acento(str(dados.get("sigla") or "")).strip().upper()
    rotulo = " ".join(str(dados.get("rotulo") or "").split())
    categoria = str(dados.get("categoria") or "").strip().upper()
    if not sigla or not _SIGLA_VALIDA.match(sigla):
        raise ValueError(f"Informe a sigla: até {MAX_SIGLA} letras ou números, sem espaço.")
    if not rotulo or len(rotulo) > MAX_ROTULO:
        raise ValueError(f"Informe o nome do status (até {MAX_ROTULO} caracteres).")
    if categoria not in CATEGORIAS:
        raise ValueError("Escolha como o status entra no cálculo.")
    saida = {"sigla": sigla, "rotulo": rotulo, "categoria": categoria, "ativo": bool(dados.get("ativo", True))}
    if novo:
        codigo = normalizar_codigo(dados.get("codigo") or rotulo)
        if not codigo or not _CODIGO_VALIDO.match(codigo):
            raise ValueError("Código inválido: use letras ou números (até 20).")
        if codigo in CATEGORIA_SISTEMA:
            raise ValueError("Este código já é de um status do sistema: escolha outro nome ou código.")
        saida["codigo"] = codigo
    if sigla in SIGLA_SISTEMA.values():
        raise ValueError("Esta sigla já é de um status do sistema: escolha outra.")
    return saida


# ------------------------------------------------------------------ TO vale daquele dia em diante (regra do Paulo, 30/nov/2026)
def dias_turnover_herdado(
    linhas: Iterable[tuple[int, date, str, bool]], ini: date, fim: date, desligamentos: Mapping[int, date] | None = None
) -> set[tuple[int, date]]:
    """Dias de [ini, fim] em que o operador está em TO HERDADO (sem lançar dia a dia; nada é gravado no banco).

    `linhas` = (id_operador, data, status, manual) dos lançamentos da operação-base (todas as escalas dela) que importam:
    desde o último TO anterior a `ini` (ou desde `ini`) até `fim`. Regra: o TO mais recente com data <= D vale para D, a
    menos que exista um lançamento MANUAL diferente de TO depois da data do TO e <= D (readmissão/correção). Lançamento
    automático (1º login) não desfaz o TO e, no dia em TO, é substituído por ele. Só o TURNOVER propaga: status
    personalizados "fora do cálculo" valem só no dia lançado. O próprio dia do TO lançado não entra (já é TO explícito).
    `desligamentos` (id -> X, V081): desligamento irreversível; vale como TO em X e nenhum lançamento manual de X em diante o desfaz.
    """
    eventos: dict[int, dict[date, int]] = {}  # 2 = TO, 1 = manual (outro status), 0 = automático
    desligamentos = {int(k): v for k, v in (desligamentos or {}).items()}
    for id_operador, data, status_dia, manual in linhas:
        nivel = 2 if str(status_dia or "").strip().upper() == TURNOVER else (1 if manual else 0)
        x = desligamentos.get(int(id_operador))
        if nivel == 1 and x is not None and data >= x:
            nivel = 0  # Turnover registrado (V081) é irreversível: lançamento manual que "readmite" a partir de X é ignorado
        ev = eventos.setdefault(int(id_operador), {})
        ev[data] = max(ev.get(data, -1), nivel)
    for id_operador, x in desligamentos.items():  # o evento vale como TO em X mesmo que o lançamento tenha sido apagado
        eventos.setdefault(id_operador, {})[x] = 2
    saida: set[tuple[int, date]] = set()
    um_dia = timedelta(days=1)
    for id_operador, ev in eventos.items():
        datas = sorted(ev)
        em_to = False
        for i, d in enumerate(datas):
            if ev[d] == 2:
                em_to = True
            elif ev[d] == 1:
                em_to = False
            if not em_to:
                continue
            proxima = datas[i + 1] if i + 1 < len(datas) else fim + um_dia
            dia = max(d if ev[d] == 0 else d + um_dia, ini)
            while dia < proxima and dia <= fim:
                saida.add((id_operador, dia))
                dia += um_dia
    return saida


# ------------------------------------------------------------------ presença única por pessoa+dia na operação (Paulo, 08/12/2026)
def escolher_presencas(linhas: Iterable[tuple], chave_escala: str) -> list[tuple]:
    """Uma linha por (id_operador, data) entre as escalas da mesma operação-base ("OP" e "OP::ESCALA"). Só leitura.

    `linhas` = (id_operador, data, status, observacao, lancado_por, operacao, atualizado_em). Precedência: lançamento manual
    (inclui atestado, TO e férias) > automática (1º login); entre iguais, a chave da escala aberta; depois `atualizado_em` mais recente.
    Devolve as linhas escolhidas inteiras (colunas além da 7ª passam adiante, para quem precisa levar o registro junto).
    """
    exata = str(chave_escala or "").strip().casefold()
    escolhidas: dict[tuple, tuple] = {}
    for linha in linhas:
        peso = (
            str(linha[4] or "").strip() != PRESENCA_AUTOMATICA,
            str(linha[5] or "").strip().casefold() == exata,
            linha[6] is not None,
            linha[6] or 0,
        )
        chave = (int(linha[0]), linha[1])
        if chave not in escolhidas or peso > escolhidas[chave][0]:
            escolhidas[chave] = (peso, tuple(linha))
    return [linha for _peso, linha in escolhidas.values()]

"""Janela de resumo do operador (tela Equipes, etapa 7): regras puras, sem banco (testáveis sem SQL Server).

Fórmulas (documentadas aqui e no retorno da rota, campo `calculo`):
  * Presenças/faltas (últimos 60 dias, hoje incluso): uma contagem por DIA, pela CATEGORIA DE CÁLCULO do status
    (`services/wfm_presenca_status`): PRESENTE -> presenças; FALTA -> faltas injustificadas; JUSTIFICADA -> faltas justificadas
    (falta total = injustificadas + justificadas); AUSENCIA_PLANEJADA (folga, férias, INSS...) não é falta e só aparece à parte;
    FORA_CALCULO (Turnover) sai de todas as contas. Absenteísmo = faltas ÷ (presenças + faltas), igual ao Diário.
  * Horas do mês = soma, dos dias do mês corrente até hoje com presença de categoria PRESENTE, da jornada LÍQUIDA do turno
    efetivo do dia (`wfm_montagem.horario_efetivo`: turno + horário combinado/personalizado + calendário especial; só o intervalo
    "INTERVALO" é descontado, como nos relatórios WFM). Dia presente sem turno de trabalho na escala não soma (vem à parte).
  * Trocas do mês = trocas em estado final APROVADA (DESFEITA, reprovada, recusada, cancelada etc. ficam de fora) em que o
    operador é uma das partes e ao menos um dos dois dias da troca cai no mês corrente.
  * Próxima pausa / próxima saída: relógio do servidor no fuso do projeto (America/Sao_Paulo), contra as pausas PREVISTAS do dia.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any, Iterable, Mapping, Sequence

from . import wfm_pausas as pausas_svc
from . import wfm_presenca_status as ps

JANELA_PRESENCA_DIAS = 60
JANELA_HISTORICO_DIAS = 365
PROXIMOS_DIAS = 7
SEMANA = ("Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom")
ROTULO_PAUSA = {"DESCANSO": "Descanso", "REFEICAO": "Refeição", "INTERVALO": "Intervalo", "LANCHE": "Lanche", "OUTRA": "Pausa"}

SITUACAO_TRABALHO = "TRABALHO"
SITUACAO_SEM_ESCALA = "SEM_ESCALA"
ROTULO_SITUACAO = {
    "TRABALHO": "Trabalho", "FOLGA": "Folga", "DSR": "DSR", "FERIAS": "Férias", "SOBREAVISO": "Sobreaviso",
    "ESCALADO": "Escalado", SITUACAO_SEM_ESCALA: "Sem escala",
}

CALCULO = (
    "Presenças e faltas: últimos 60 dias, uma contagem por dia pela categoria do status (folga, férias e INSS não são falta; Turnover fica de fora).",
    "Absenteísmo = faltas ÷ (presenças + faltas).",
    "Horas do mês = jornada líquida do turno do dia (com horário combinado, personalizado e calendário especial; só o intervalo é descontado) "
    "dos dias do mês, até hoje, com presença de categoria Presente.",
    "Trocas do mês = trocas aprovadas (não desfeitas) em que o operador é uma das partes e um dos dias cai no mês corrente.",
    "Nota média = média das monitorias válidas (anuladas e excluídas ficam de fora; NCG vale 0) dos últimos 90 dias, pelo motor único de indicadores.",
)


def hhmm(minutos: int | float) -> str:
    total = int(round(minutos))
    return f"{total // 60:02d}:{total % 60:02d}"


def _como_data(valor: Any) -> date:
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    return date.fromisoformat(str(valor)[:10])


# ------------------------------------------------------------------ presença
def classificar_dias(registros: Iterable[Mapping[str, Any]], mapa: Mapping[str, str], principal: str = "") -> dict[date, dict]:
    """Um registro por DIA (data -> registro com `categoria`). Se o dia tem lançamento em mais de uma escala, vale a mesma
    precedência dos relatórios (`escolher_presencas`: manual > automática; escala principal; mais recente). Status desconhecido
    (sem categoria) não entra em nenhuma conta."""
    linhas = []
    for r in registros:
        dia = _como_data(r["data"])
        codigo = str(r.get("status") or "").strip().upper()
        # `categoria` já resolvida pelo repositório (catálogo da operação do lançamento) tem prioridade sobre o mapa geral.
        item = {**r, "data": dia, "status": codigo, "categoria": r["categoria"] if "categoria" in r else ps.categoria_de(codigo, mapa)}
        linhas.append((0, dia, codigo, None, r.get("lancado_por"), r.get("operacao"), r.get("atualizado_em"), item))
    return {linha[1]: linha[7] for linha in ps.escolher_presencas(linhas, principal)}


def contar_presencas(por_dia: Mapping[date, Mapping[str, Any]], ini: date, fim: date) -> dict:
    cont = {"presencas": 0, "faltas_injustificadas": 0, "faltas_justificadas": 0, "ausencias_planejadas": 0}
    for dia, r in por_dia.items():
        if not (ini <= dia <= fim):
            continue
        cat = r.get("categoria")
        if cat == ps.CATEGORIA_PRESENTE:
            cont["presencas"] += 1
        elif cat == ps.CATEGORIA_FALTA:
            cont["faltas_injustificadas"] += 1
        elif cat == ps.CATEGORIA_JUSTIFICADA:
            cont["faltas_justificadas"] += 1
        elif cat == ps.CATEGORIA_AUSENCIA_PLANEJADA:
            cont["ausencias_planejadas"] += 1
        # FORA_CALCULO e desconhecido: fora de todas as contas
    faltas = cont["faltas_injustificadas"] + cont["faltas_justificadas"]
    apurados = cont["presencas"] + faltas
    return {
        "periodo": {"ini": ini.isoformat(), "fim": fim.isoformat(), "dias": (fim - ini).days + 1},
        **cont, "faltas": faltas, "dias_apurados": apurados,
        "absenteismo_pct": round(100 * faltas / apurados, 1) if apurados else None,
    }


def pagina_historico(por_dia: Mapping[date, Mapping[str, Any]], sigla_de, rotulo_de, pagina: int, limite: int, ver_observacao: bool = False) -> dict:
    """Histórico paginado (mais recente primeiro). `sigla_de/rotulo_de(registro)` resolvem o texto do status."""
    limite = max(1, min(int(limite or 10), 100))
    ordenados = sorted(por_dia.values(), key=lambda r: r["data"], reverse=True)
    total = len(ordenados)
    paginas = max(1, -(-total // limite))
    pagina = max(1, min(int(pagina or 1), paginas))
    itens = [
        {
            "data": r["data"].isoformat(), "dia_semana": SEMANA[r["data"].weekday()], "status": r["status"], "sigla": sigla_de(r),
            "rotulo": rotulo_de(r), "categoria": r.get("categoria"),
            "observacao": (r.get("observacao") or "") if ver_observacao else None,  # texto livre: só para quem edita a escala
        }
        for r in ordenados[(pagina - 1) * limite: pagina * limite]
    ]
    return {"itens": itens, "pagina": pagina, "limite": limite, "total": total, "paginas": paginas}


# ------------------------------------------------------------------ horas
def horas_do_mes(presentes: Iterable[date], minutos_por_dia: Mapping[date, int], hoje: date) -> dict:
    """`presentes`: dias com presença de categoria PRESENTE; `minutos_por_dia`: jornada líquida do turno de trabalho de cada dia."""
    ini = hoje.replace(day=1)
    dias = sorted(d for d in set(presentes) if ini <= d <= hoje)
    com_turno = [d for d in dias if minutos_por_dia.get(d, 0) > 0]
    total = sum(minutos_por_dia[d] for d in com_turno)
    return {
        "ano_mes": f"{hoje.year}-{hoje.month:02d}", "ate": hoje.isoformat(), "minutos": total, "horas": round(total / 60, 2), "hhmm": hhmm(total),
        "dias_presentes": len(dias), "dias_somados": len(com_turno), "dias_presentes_sem_turno": len(dias) - len(com_turno),
    }


# ------------------------------------------------------------------ próximos dias
def descrever_dia(dia: date, item: Mapping[str, Any] | None) -> dict:
    """`item` = {codigo, nome, tipo, entrada, saida} do turno EFETIVO do dia (None = dia sem item de escala)."""
    base = {"data": dia.isoformat(), "dia_semana": SEMANA[dia.weekday()]}
    if not item:
        return {**base, "situacao": SITUACAO_SEM_ESCALA, "rotulo": ROTULO_SITUACAO[SITUACAO_SEM_ESCALA], "codigo": None, "turno": None,
                "entrada": None, "saida": None, "horario": None}
    tipo = str(item.get("tipo") or "").upper()
    trabalha = tipo == SITUACAO_TRABALHO and bool(item.get("entrada") and item.get("saida"))
    return {
        **base, "situacao": tipo or SITUACAO_SEM_ESCALA, "rotulo": ROTULO_SITUACAO.get(tipo, tipo.title()),
        "codigo": item.get("codigo"), "turno": item.get("nome") or item.get("codigo"),
        "entrada": item.get("entrada") if trabalha else None, "saida": item.get("saida") if trabalha else None,
        "horario": f"{item['entrada']}–{item['saida']}" if trabalha else None,
    }


def escolher_item_do_dia(candidatos: Sequence[Mapping[str, Any]]) -> Mapping[str, Any] | None:
    """Mais de uma escala no mesmo dia (raro): vale a de trabalho; senão a primeira."""
    for c in candidatos:
        if str(c.get("tipo") or "").upper() == SITUACAO_TRABALHO:
            return c
    return candidatos[0] if candidatos else None


# ------------------------------------------------------------------ hoje: pausas, próxima pausa, próxima saída
def pausas_do_dia(pausas: Sequence[Mapping[str, Any]]) -> list[dict]:
    saida = []
    for p in pausas:
        try:
            ini = pausas_svc.hhmm_para_min(str(p["inicio"])[:5])
        except (ValueError, KeyError):
            continue
        dur = int(p.get("duracao_min") or 0)
        tipo = str(p.get("tipo") or "").upper()
        saida.append({
            "inicio": pausas_svc.min_para_hhmm(ini), "fim": pausas_svc.min_para_hhmm(ini + dur), "duracao_min": dur,
            "tipo": tipo, "rotulo": ROTULO_PAUSA.get(tipo, tipo.title()),
        })
    return saida


def proximas_marcas(agora: datetime, turno: Mapping[str, Any] | None, pausas: Sequence[Mapping[str, Any]]) -> dict:
    """`proxima_pausa` e `proxima_saida` ("HH:MM" ou None) no relógio de `agora` (já no fuso do projeto).

    Só vale com turno de TRABALHO hoje. Turno que atravessa a meia-noite: os horários depois de 00:00 contam na linha do tempo do
    turno (como em `wfm_pausas.desenrolar`); a parte do turno de ontem que invade hoje de madrugada não é considerada.
    Pausa futura = início depois de agora. Turno já encerrado: sem próxima saída (nem pausa)."""
    vazio = {"proxima_pausa": None, "proxima_saida": None, "turno_encerrado": False, "turno_iniciado": False}
    if not turno or str(turno.get("tipo") or "").upper() != SITUACAO_TRABALHO or not turno.get("entrada") or not turno.get("saida"):
        return vazio
    entrada_min, saida_min = pausas_svc.janela_do_turno(str(turno["entrada"]), str(turno["saida"]))
    agora_min = agora.hour * 60 + agora.minute
    if agora_min >= saida_min:
        return {**vazio, "turno_encerrado": True, "turno_iniciado": True}
    futuras = []
    for p in pausas:
        try:
            inicio = pausas_svc.desenrolar(str(p["inicio"])[:5], entrada_min)
        except (ValueError, KeyError):
            continue
        if inicio > agora_min:
            futuras.append(inicio)
    return {
        "proxima_pausa": pausas_svc.min_para_hhmm(min(futuras)) if futuras else None,
        "proxima_saida": pausas_svc.min_para_hhmm(saida_min),
        "turno_encerrado": False, "turno_iniciado": agora_min >= entrada_min,
    }


# ------------------------------------------------------------------ férias
MAX_DIAS_FERIAS = 60


def dias_de_ferias(saida: date, volta: date) -> list[date]:
    """Dias de férias = da data de SAÍDA até a VÉSPERA da data de VOLTA (a volta é o primeiro dia de retorno ao trabalho)."""
    if volta <= saida:
        raise ValueError("A data de volta precisa ser depois da data de saída.")
    n = (volta - saida).days
    if n > MAX_DIAS_FERIAS:
        raise ValueError(f"Férias de no máximo {MAX_DIAS_FERIAS} dias por lançamento.")
    return [saida + timedelta(days=i) for i in range(n)]

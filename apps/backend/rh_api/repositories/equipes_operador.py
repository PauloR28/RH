"""Janela de resumo do operador (tela Equipes, etapa 7). Mixin do DatabaseRepository, SQL puro (pyodbc), SÓ LEITURA.

Reaproveita o que já existe, sem consulta por operador dentro de laço (o custo é constante, ~12 consultas):
  * escala e horário efetivo: `wfm_escala_itens` + `_wfm_turnos_modelo` + calendário especial + `wfm_montagem.horario_efetivo`
    (turno, horário combinado/personalizado e calendário, igual aos relatórios WFM);
  * presença: `wfm_presencas` + catálogo de status da operação (`_wfm_catalogo_personalizado`) -> categoria de cálculo;
  * monitoria: `_mon_linhas` (já aplica SQL_MONITORIA_NAO_EXCLUIDA) + motor único `monitoria_indicadores.resumo`;
  * pausas: `wfm_pausas` do dia. Trocas: `wfm_trocas` (estado APROVADA).

Escopo (servidor): Operador nunca; Supervisor só quem está na equipe dele (`usuarios_supervisores`); Control Desk/Gestor/Qualidade
nas operações vinculadas; Administrador todas (e sempre cortado pelo módulo aberto). Fórmulas: `services/equipe_operador.py`.
"""

from __future__ import annotations

from collections import Counter
from datetime import date, datetime, timedelta
from typing import Any

from fastapi import HTTPException, status

from ..alcance import EQUIPE, PROPRIO, alcance
from ..rbac import RELHUB_PERMISSAO_BASE, ROLE_OPERATOR, papel
from ..services import equipe_operador as eo
from ..services import monitoria_indicadores as indicadores
from ..services import relatorio_exportacao as exportacao
from ..services import wfm_presenca_status as ps
from ..services import wfm_scope
from ..services.helpers import normalize_text
from ..services.wfm_historico import FUSO_BRASIL
from ..services.wfm_montagem import EventoCalendario, horario_efetivo
from .usuarios_status import nome_com_situacao

JANELA_MONITORIA_DIAS = 90
CHAVE_HISTORICO_MONITORIA = "relhub.monitoria.historico"
MAX_DIAS_EXPORTACAO = 366


def _http(codigo: int, detalhe: str) -> HTTPException:
    return HTTPException(status_code=codigo, detail=detalhe)


def _marcadores(itens) -> str:
    return ",".join("?" for _ in itens)


def _fim_do_mes(d: date) -> date:
    return date(d.year + (d.month == 12), (d.month % 12) + 1, 1) - timedelta(days=1)


class EquipesOperadorRepositoryMixin:
    # ------------------------------------------------------------------
    # Relógio e escopo
    # ------------------------------------------------------------------
    def _eqo_agora(self) -> datetime:
        """Relógio do servidor no fuso do projeto (ponto único para testes)."""
        return datetime.now(FUSO_BRASIL).replace(tzinfo=None, microsecond=0)

    def _eqo_carregar_operador(self, cursor, user, id_operador: int) -> dict:
        """Operador + escopo do usuário. 404 (inexistente ou não é Operador) / 403 (fora do alcance de quem pede)."""
        if alcance(user.perfil).wfm == PROPRIO:
            raise _http(status.HTTP_403_FORBIDDEN, "Seu perfil não consulta o resumo de operadores.")
        cursor.execute(
            "SELECT u.id_usuario, u.nome, u.sobrenome, u.perfil_id, u.status, u.id_equipe, e.nome, s.nome, s.sobrenome "
            "FROM dbo.usuarios u LEFT JOIN dbo.equipes_operacao e ON e.id_equipe = u.id_equipe "
            "LEFT JOIN dbo.usuarios s ON s.id_usuario = e.id_supervisor WHERE u.id_usuario = ?",
            (int(id_operador),),
        )
        row = cursor.fetchone()
        if not row or papel(row[3]) != ROLE_OPERATOR:
            raise _http(status.HTTP_404_NOT_FOUND, "Operador não encontrado.")
        cursor.execute("SELECT operacao FROM dbo.usuarios_operacoes WHERE id_usuario = ?", (int(id_operador),))
        operacoes = sorted({normalize_text(r[0]) for r in cursor.fetchall() if normalize_text(r[0])})
        permitidas = wfm_scope.operacoes_do_usuario(user)  # None = todas (já cortada pelo módulo aberto)
        if permitidas is not None and not any(wfm_scope.operacao_base(o) in permitidas for o in operacoes):
            raise _http(status.HTTP_403_FORBIDDEN, "Este operador está fora do seu acesso.")
        if alcance(user.perfil).wfm == EQUIPE:
            cursor.execute(
                "SELECT TOP 1 1 FROM dbo.usuarios_supervisores WHERE id_operador = ? AND id_supervisor = ?",
                (int(id_operador), int(user.id_usuario or 0)),
            )
            if not cursor.fetchone():
                raise _http(status.HTTP_403_FORBIDDEN, "Este operador não está na sua equipe.")
        return {
            "id_usuario": int(row[0]), "nome": nome_com_situacao(f"{normalize_text(row[1])} {normalize_text(row[2])}".strip(), row[4]),
            "status": normalize_text(row[4]), "id_equipe": int(row[5]) if row[5] else None, "equipe": normalize_text(row[6]),
            "supervisor": f"{normalize_text(row[7])} {normalize_text(row[8])}".strip(), "operacoes": operacoes,
        }

    # ------------------------------------------------------------------
    # Leituras compartilhadas
    # ------------------------------------------------------------------
    def _eqo_dias_efetivos(self, cursor, id_operador: int, ini: date, fim: date) -> dict[date, list[dict]]:
        """data -> itens de escala do operador (uma linha por escala) já com o horário EFETIVO do dia."""
        cursor.execute(
            "SELECT operacao, data, id_turno, entrada_ajuste, saida_ajuste FROM dbo.wfm_escala_itens "
            "WHERE id_operador = ? AND data BETWEEN ? AND ?",
            (int(id_operador), ini, fim),
        )
        itens = cursor.fetchall()
        saida: dict[date, list[dict]] = {}
        if not itens:
            return saida
        modelos: dict[str, dict] = {}
        eventos: dict[str, list[EventoCalendario]] = {}
        for op in sorted({normalize_text(r[0]) for r in itens}):
            modelos[op] = self._wfm_turnos_modelo(cursor, op)
            cursor.execute(
                "SELECT tipo, data_ini, data_fim, id_turno, entrada, saida FROM dbo.wfm_calendario_especial "
                "WHERE operacao = ? AND ativo = 1 AND data_ini <= ? AND data_fim >= ?",
                (op, fim, ini),
            )
            eventos[op] = [EventoCalendario(normalize_text(r[0]), r[1], r[2], r[3], r[4], r[5]) for r in cursor.fetchall()]
        for op_raw, dia, id_turno, ent_aj, sai_aj in itens:
            op = normalize_text(op_raw)
            dia = dia.date() if isinstance(dia, datetime) else dia
            turno = modelos[op].get(int(id_turno))
            if turno is None:
                continue
            ajuste = (normalize_text(ent_aj), normalize_text(sai_aj)) if ent_aj and sai_aj else None
            h = horario_efetivo(dia, turno, modelos[op], eventos[op], ajuste)
            saida.setdefault(dia, []).append({
                "operacao": op, "codigo": h["codigo"], "nome": h["codigo"], "tipo": h["tipo"], "entrada": h["entrada"], "saida": h["saida"],
                "minutos": h["minutos"],
            })
        return saida

    def _eqo_presencas(self, cursor, id_operador: int, ini: date, fim: date) -> tuple[list[dict], dict[str, dict]]:
        """Lançamentos do operador no período (todas as escalas), já com a categoria de cálculo de cada status. Devolve também
        o catálogo de status personalizados por operação-base (sigla/rótulo para exibição)."""
        cursor.execute(
            "SELECT operacao, data, status, observacao, lancado_por, atualizado_em FROM dbo.wfm_presencas WHERE id_operador = ? AND data BETWEEN ? AND ?",
            (int(id_operador), ini, fim),
        )
        linhas = cursor.fetchall()
        catalogos: dict[str, dict] = {}
        registros = []
        for op, dia, st, obs, por, em in linhas:
            op = normalize_text(op)
            base = wfm_scope.operacao_base(op)
            if base not in catalogos:
                catalogos[base] = self._wfm_catalogo_personalizado(cursor, base)
            codigo = normalize_text(st).upper()
            mapa = {c: v["categoria"] for c, v in catalogos[base].items()}
            registros.append({
                "operacao": op, "data": dia, "status": codigo, "observacao": normalize_text(obs), "lancado_por": normalize_text(por),
                "categoria": ps.categoria_de(codigo, mapa), "_base": base, "atualizado_em": em,
            })
        return registros, catalogos

    @staticmethod
    def _eqo_texto_status(catalogos: dict[str, dict]):
        def sigla(r: dict) -> str:
            return ps.SIGLA_SISTEMA.get(r["status"]) or (catalogos.get(r.get("_base"), {}).get(r["status"]) or {}).get("sigla") or r["status"][:4]

        def rotulo(r: dict) -> str:
            return ps.ROTULO_SISTEMA.get(r["status"]) or (catalogos.get(r.get("_base"), {}).get(r["status"]) or {}).get("rotulo") or r["status"]

        return sigla, rotulo

    def _eqo_nomes_escalas(self, cursor, chaves: list[str]) -> dict[str, str]:
        if not chaves:
            return {}
        bases = sorted({wfm_scope.operacao_base(c) for c in chaves})
        cursor.execute(f"SELECT chave, nome FROM dbo.operacoes WHERE chave IN ({_marcadores(bases)})", tuple(bases))  # nosec B608 - só marcadores "?"
        nomes_base = {normalize_text(r[0]): normalize_text(r[1]) for r in cursor.fetchall()}
        tipos = [c for c in chaves if wfm_scope.eh_tipo_escala(c)]
        nomes_tipo: dict[str, str] = {}
        if tipos:
            cursor.execute(f"SELECT chave, nome FROM dbo.wfm_tipos_escala WHERE chave IN ({_marcadores(tipos)})", tuple(tipos))  # nosec B608 - só marcadores "?"
            nomes_tipo = {normalize_text(r[0]): normalize_text(r[1]) for r in cursor.fetchall()}
        saida = {}
        for c in chaves:
            base = nomes_base.get(wfm_scope.operacao_base(c)) or wfm_scope.operacao_base(c)
            saida[c] = f"{base} · {nomes_tipo[c]}" if c in nomes_tipo else base
        return saida

    @staticmethod
    def _eqo_escala_principal(itens_mes: dict[date, list[dict]], operacoes_operador: list[str]) -> tuple[str | None, Counter]:
        """Escala do operador = a que tem MAIS dias (itens) no mês corrente; empate: a operação-base antes dos tipos, depois a ordem
        alfabética. Sem item no mês: a única operação do operador, se for uma só (senão, nenhuma)."""
        cont: Counter = Counter()
        for lista in itens_mes.values():
            for i in lista:
                cont[i["operacao"]] += 1
        if cont:
            principal = sorted(cont, key=lambda o: (-cont[o], wfm_scope.eh_tipo_escala(o), o))[0]
            return principal, cont
        return (operacoes_operador[0] if len(operacoes_operador) == 1 else None), cont

    def _eqo_chave_principal(self, cursor, op: dict, hoje: date) -> str:
        """Escala principal do mês corrente (a mesma do Resumo), para o histórico e a exportação escolherem a mesma presença."""
        itens = self._eqo_dias_efetivos(cursor, op["id_usuario"], hoje.replace(day=1), _fim_do_mes(hoje))
        return self._eqo_escala_principal(itens, op["operacoes"])[0] or ""

    # ------------------------------------------------------------------
    # Resumo
    # ------------------------------------------------------------------
    def eqo_resumo(self, user, id_operador: int, *, pagina: int = 1, limite: int = 10) -> dict:
        agora = self._eqo_agora()
        hoje = agora.date()
        conn = self._connect()
        try:
            cursor = conn.cursor()
            op = self._eqo_carregar_operador(cursor, user, id_operador)
            id_operador = op["id_usuario"]
            ini_mes, fim_mes = hoje.replace(day=1), _fim_do_mes(hoje)
            # 1) Escala: itens do mês corrente até o fim da janela de 7 dias (uma consulta + turnos/calendário por escala).
            dias = self._eqo_dias_efetivos(cursor, id_operador, ini_mes, max(fim_mes, hoje + timedelta(days=eo.PROXIMOS_DIAS - 1)))
            do_mes = {d: v for d, v in dias.items() if ini_mes <= d <= fim_mes}
            principal, contagem_escalas = self._eqo_escala_principal(do_mes, op["operacoes"])
            nomes = self._eqo_nomes_escalas(cursor, sorted({*contagem_escalas, *([principal] if principal else [])}))
            escala = None
            if principal:
                escala = {
                    "chave": principal, "nome": nomes.get(principal, principal), "dias_no_mes": int(contagem_escalas.get(principal, 0)),
                    "outras": [{"chave": c, "nome": nomes.get(c, c), "dias_no_mes": n} for c, n in contagem_escalas.most_common() if c != principal],
                }

            def do_dia(d: date):
                return eo.escolher_item_do_dia(dias.get(d, []))

            # 2) Presença (365 dias, uma consulta) -> contagem de 60 dias, horas do mês e histórico paginado.
            registros, catalogos = self._eqo_presencas(cursor, id_operador, hoje - timedelta(days=eo.JANELA_HISTORICO_DIAS - 1), hoje)
            por_dia = eo.classificar_dias(registros, {}, principal or "")
            sigla, rotulo = self._eqo_texto_status(catalogos)
            presenca = eo.contar_presencas(por_dia, hoje - timedelta(days=eo.JANELA_PRESENCA_DIAS - 1), hoje)
            minutos = {d: max((i["minutos"] for i in v if i["tipo"] == eo.SITUACAO_TRABALHO), default=0) for d, v in dias.items()}
            presentes = [d for d, r in por_dia.items() if r.get("categoria") == ps.CATEGORIA_PRESENTE]
            horas = eo.horas_do_mes(presentes, minutos, hoje)

            # 3) Hoje: pausas previstas e marcas no relógio do servidor.
            turno_hoje = do_dia(hoje)
            pausas_hoje: list[dict] = []
            if turno_hoje:
                cursor.execute(
                    "SELECT operacao, tipo, inicio, duracao_min FROM dbo.wfm_pausas WHERE id_operador = ? AND data = ? ORDER BY ordem",
                    (id_operador, hoje),
                )
                pausas_hoje = [
                    {"tipo": normalize_text(r[1]), "inicio": normalize_text(r[2]), "duracao_min": int(r[3])}
                    for r in cursor.fetchall() if normalize_text(r[0]) == turno_hoje["operacao"]
                ]
            marcas = eo.proximas_marcas(agora, turno_hoje, pausas_hoje)

            # 4) Trocas aprovadas do mês.
            cursor.execute(
                "SELECT COUNT(*) FROM dbo.wfm_trocas WHERE estado = 'APROVADA' AND (id_solicitante = ? OR id_alvo = ?) "
                "AND ((data_a BETWEEN ? AND ?) OR (data_b BETWEEN ? AND ?))",
                (id_operador, id_operador, ini_mes, fim_mes, ini_mes, fim_mes),
            )
            trocas = int(cursor.fetchone()[0] or 0)

            # 5) Monitoria (motor único; só para quem consulta monitorias).
            monitoria = None
            if user.has_permission("monitoria.visualizar"):
                linhas = self._mon_linhas(
                    cursor, ["m.id_operador = ?", "m.data_monitoria >= DATEADD(day, ?, CAST(GETDATE() AS DATE))"],
                    [id_operador, -JANELA_MONITORIA_DIAS], com_respostas=False,
                )
                r = indicadores.resumo(linhas)
                monitoria = {
                    "periodo_dias": JANELA_MONITORIA_DIAS, "quantidade": r["quantidade_validas"], "realizadas": r["quantidade_realizadas"],
                    "anuladas": r["quantidade_anuladas"], "nota_media": r["nota_media"], "faixa": (r.get("faixa") or {}).get("label"),
                }
            pode_historico = bool(
                user.has_permission(CHAVE_HISTORICO_MONITORIA) and user.has_permission(RELHUB_PERMISSAO_BASE.get(CHAVE_HISTORICO_MONITORIA, "monitoria.relatorios"))
            )
        finally:
            conn.close()
        return {
            "gerado_em": agora.isoformat(),
            "operador": {k: op[k] for k in ("id_usuario", "nome", "status", "id_equipe", "equipe", "supervisor", "operacoes")},
            "escala": escala,
            "turno_hoje": eo.descrever_dia(hoje, turno_hoje),
            "hoje": {
                "data": hoje.isoformat(), "pausas": eo.pausas_do_dia(pausas_hoje), "proxima_pausa": marcas["proxima_pausa"],
                "proxima_saida": marcas["proxima_saida"], "turno_encerrado": marcas["turno_encerrado"], "turno_iniciado": marcas["turno_iniciado"],
            },
            "proxima_pausa": marcas["proxima_pausa"],
            "proxima_saida": marcas["proxima_saida"],
            "presenca": presenca,
            "monitoria": monitoria,
            "pode_ver_historico_monitoria": pode_historico,
            "trocas_mes": {"ano_mes": f"{hoje.year}-{hoje.month:02d}", "total": trocas},
            "horas_mes": horas,
            "proximos_dias": [eo.descrever_dia(hoje + timedelta(days=i), do_dia(hoje + timedelta(days=i))) for i in range(eo.PROXIMOS_DIAS)],
            "historico_presenca": eo.pagina_historico(por_dia, sigla, rotulo, pagina, limite, user.has_permission("wfm.escala.editar")),
            "acoes": {
                "atribuir_ferias": bool(user.has_permission("wfm.escala.editar")),
                "exportar": bool(user.has_permission("equipes.exportar")),
                "transferir_equipe": bool(user.has_permission("equipes.membros.editar") or user.has_permission("equipes.mover")),
                "mudar_operacao": bool(user.has_permission("monitoria.usuarios")),
            },
            "calculo": list(eo.CALCULO),
        }

    def eqo_historico(self, user, id_operador: int, *, pagina: int = 1, limite: int = 10) -> dict:
        """Só o histórico de presença (paginação sem refazer o resumo inteiro)."""
        hoje = self._eqo_agora().date()
        conn = self._connect()
        try:
            cursor = conn.cursor()
            op = self._eqo_carregar_operador(cursor, user, id_operador)
            registros, catalogos = self._eqo_presencas(cursor, op["id_usuario"], hoje - timedelta(days=eo.JANELA_HISTORICO_DIAS - 1), hoje)
            principal = self._eqo_chave_principal(cursor, op, hoje)
        finally:
            conn.close()
        sigla, rotulo = self._eqo_texto_status(catalogos)
        return eo.pagina_historico(eo.classificar_dias(registros, {}, principal), sigla, rotulo, pagina, limite, user.has_permission("wfm.escala.editar"))

    # ------------------------------------------------------------------
    # Exportação do mini relatório de presença/falta
    # ------------------------------------------------------------------
    def eqo_exportar_presenca(self, user, id_operador: int, data_ini: Any, data_fim: Any, formato: str = "xlsx") -> tuple[bytes, str, str]:
        formato = normalize_text(formato).lower() or "xlsx"
        if formato not in exportacao.FORMATOS:
            raise _http(status.HTTP_400_BAD_REQUEST, "Formato inválido. Use xlsx, csv ou pdf.")
        try:
            ini, fim = date.fromisoformat(str(data_ini)), date.fromisoformat(str(data_fim))
        except ValueError:
            raise _http(status.HTTP_400_BAD_REQUEST, "Período inválido (AAAA-MM-DD).") from None
        if fim < ini:
            raise _http(status.HTTP_400_BAD_REQUEST, "A data final não pode ser anterior à inicial.")
        if (fim - ini).days + 1 > MAX_DIAS_EXPORTACAO:
            raise _http(status.HTTP_400_BAD_REQUEST, f"Período máximo de {MAX_DIAS_EXPORTACAO} dias.")
        hoje = self._eqo_agora().date()
        conn = self._connect()
        try:
            cursor = conn.cursor()
            op = self._eqo_carregar_operador(cursor, user, id_operador)
            id_operador = op["id_usuario"]
            registros, catalogos = self._eqo_presencas(cursor, id_operador, ini, fim)
            dias = self._eqo_dias_efetivos(cursor, id_operador, ini, fim)
            principal = self._eqo_chave_principal(cursor, op, hoje)
        finally:
            conn.close()
        por_dia = eo.classificar_dias(registros, {}, principal)
        sigla, rotulo = self._eqo_texto_status(catalogos)
        datas = sorted(set(por_dia) | {d for d, v in dias.items() if ini <= d <= min(fim, hoje) and eo.escolher_item_do_dia(v)
                                         and eo.escolher_item_do_dia(v)["tipo"] == eo.SITUACAO_TRABALHO})
        linhas = []
        for d in datas:
            r = por_dia.get(d)
            item = eo.escolher_item_do_dia(dias.get(d, []))
            trabalha = bool(item and item["tipo"] == eo.SITUACAO_TRABALHO)
            horas = round(item["minutos"] / 60, 2) if r and r.get("categoria") == ps.CATEGORIA_PRESENTE and item and trabalha else ""
            linhas.append([
                d.strftime("%d/%m/%Y"), eo.SEMANA[d.weekday()], (item or {}).get("codigo") or "",
                f"{item['entrada']}–{item['saida']}" if trabalha and item.get("entrada") else "",
                rotulo(r) if r else "Sem lançamento", sigla(r) if r else "",
                ps.CATEGORIAS.get(r.get("categoria"), "") if r and r.get("categoria") else "", horas,
            ])  # observação e quem lançou (texto livre/dado pessoal) não saem na exportação
        resumo = eo.contar_presencas(por_dia, ini, fim)
        colunas = ["Data", "Dia", "Turno", "Horário", "Status", "Sigla", "Categoria de cálculo", "Horas (se presente)"]
        filtros = [
            ("Operador", op["nome"]), ("Equipe", op["equipe"] or "—"), ("Período", f"{ini.strftime('%d/%m/%Y')} a {fim.strftime('%d/%m/%Y')}"),
            ("Presenças", str(resumo["presencas"])), ("Faltas", f"{resumo['faltas']} ({resumo['faltas_justificadas']} justificadas)"),
            ("Absenteísmo", f"{resumo['absenteismo_pct']}%" if resumo["absenteismo_pct"] is not None else "—"),
        ]
        titulo = f"Presença e faltas — {op['nome']}"
        limite = exportacao.LIMITE_LINHAS_PDF if formato == "pdf" else exportacao.LIMITE_LINHAS
        if len(linhas) > limite:
            raise _http(413, "Período grande demais para o formato escolhido. Reduza o período.")
        if formato == "csv":
            conteudo = exportacao.gerar_csv(colunas, linhas)
        elif formato == "pdf":
            conteudo = exportacao.gerar_pdf(titulo, filtros, colunas, linhas)
        else:
            conteudo = exportacao.gerar_xlsx(titulo, filtros, colunas, linhas)
        return conteudo, exportacao.nome_arquivo(f"presenca-operador-{op['id_usuario']}", formato), exportacao.MIME[formato]

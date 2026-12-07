"""WFM — gestão de escalas: lista (ativas, inativas), criar, duplicar para outra operação e excluir. Mixin do DatabaseRepository.

Uma "escala" é a escala principal da operação (chave = a própria operação) ou uma escala criada pelo usuário, que reaproveita
os tipos de escala (`wfm_tipos_escala`, chave virtual `OPERACAO::SLUG`). Ativar/desativar, nome, jornada e aprovadores ficam em
`wfm_operacao_config`/`wfm_aprovadores`/`wfm_tipos_escala` (ver wfm_aprovacao.py). Criar, duplicar, excluir e configurar exigem
`wfm.escala.criar` (Supervisor, Control Desk, Analista de TI); o Gestor só visualiza e aprova.
"""

from __future__ import annotations

import json
import math
from datetime import date, datetime, timedelta

from fastapi import HTTPException, status

from ..alcance import EQUIPE, PROPRIO, alcance
from ..services import wfm_dias_semana as dias_semana
from ..services import wfm_pausas as regras_pausas
from ..services import wfm_scope
from ..services import wfm_trocas as regras_trocas
from ..services.helpers import normalize_text
from ..services.wfm_montagem import dias_do_mes
from .usuarios_desligamento import desligamentos_da_operacao
from .wfm_escala import _exigir_ano_mes
from .wfm_pausas_repo import TIPOS_PAUSA_PROGRAMADA

MESES_DESTINO_MAX = 12  # "Duplicar para outro mês": até 12 meses depois do mês de origem
JANELA_RESTAURAR_DIAS = 15  # escala excluída (lógica) pode ser restaurada em até 15 dias


def _somar_meses(ano_mes: str, meses: int) -> str:
    ano, mes = (int(p) for p in ano_mes.split("-"))
    total = ano * 12 + (mes - 1) + meses
    return f"{total // 12}-{total % 12 + 1:02d}"


def _mes_seguinte(ano_mes: str) -> str:
    return _somar_meses(ano_mes, 1)


def _meses_destino(ano_mes: str, fechados: set[str]) -> list[str]:
    """Meses para onde a escala de `ano_mes` pode ser duplicada: os 12 seguintes, menos os já fechados."""
    return [m for m in (_somar_meses(ano_mes, n) for n in range(1, MESES_DESTINO_MAX + 1)) if m not in fechados]


def _validar_destino(ano_mes: str, destino: str, fechados: set[str]) -> str:
    destino = _exigir_ano_mes(destino)
    if destino <= ano_mes:
        raise _http(status.HTTP_400_BAD_REQUEST, "O mês de destino precisa ser posterior ao mês de origem.")
    if destino > _somar_meses(ano_mes, MESES_DESTINO_MAX):
        raise _http(status.HTTP_400_BAD_REQUEST, f"O mês de destino pode ser no máximo {MESES_DESTINO_MAX} meses depois do mês de origem.")
    if destino in fechados:
        raise _http(status.HTTP_409_CONFLICT, "O mês de destino está fechado: a escala não pode ser copiada para ele.")
    return destino


def _planejar_copia(origem: dict, ocupados: set, turnos_ativos: set[int], validos: set[int], ano_mes: str, destino_mes: str) -> list[tuple[dict, date]]:
    """Itens a gravar no destino e o dia de origem de cada um. Só dias VAZIOS no destino, só turnos ativos e só colaboradores
    válidos (`validos` já vem restrito à equipe quando o alcance é EQUIPE). `origem`: (id_operador, data) -> linha do item."""
    por_dia_semana: dict[int, list] = {}
    for d in dias_do_mes(ano_mes):
        por_dia_semana.setdefault(d.weekday(), []).append(d)
    copias: list[tuple[dict, date]] = []
    for id_operador in sorted({k[0] for k in origem} & validos):
        for dia in dias_do_mes(destino_mes):
            if (id_operador, dia) in ocupados:
                continue
            fonte = _data_de_origem(dia, por_dia_semana)
            linha = origem.get((id_operador, fonte)) if fonte else None
            if not linha or int(linha[2]) not in turnos_ativos:
                continue
            item = {"id_operador": id_operador, "data": dia.isoformat(), "id_turno": int(linha[2]), "manual": bool(linha[5])}
            if linha[3] and linha[4]:
                item.update({"ajustar_horario": True, "entrada": normalize_text(linha[3]), "saida": normalize_text(linha[4])})
            copias.append((item, fonte))
    return copias


def _desfazer_trocas(origem: dict, pausas: dict, trocas: list[tuple[int, int, list[dict]]], dias: list[date]) -> tuple[dict, dict]:
    """Escala ORIGINAL do mês, sem as trocas aprovadas (a duplicação não assume trocas). Só leitura: devolve cópias.
    `origem`: (id_operador, data) -> linha (id_operador, data, id_turno, entrada_ajuste, saida_ajuste, manual);
    `pausas`: (id_operador, data) -> pausas; `trocas`: (id_solicitante, id_alvo, base) em ordem de aplicação, onde `base` é o
    base_json da troca (células ANTES dela). Vale o base da troca MAIS ANTIGA que tocou a célula; id_turno None = sem escala.
    A troca é 100% (turno + horário + pausas): o horário e as pausas originais de (A, d) estão hoje com o parceiro em d, e só
    são reaproveitados quando o turno atual do parceiro é o turno original esperado; senão fica só o turno, sem ajuste/pausas."""
    no_mes = set(dias)
    originais: dict[tuple[int, date], tuple[int | None, int]] = {}
    for id_a, id_b, base in trocas:
        try:  # base_json corrompido: ignora só essa troca (a célula fica como está hoje), sem derrubar a duplicação
            celulas = [((int(b["id_operador"]), date.fromisoformat(str(b["data"])[:10])), None if b.get("id_turno") is None else int(b["id_turno"]))
                       for b in base]
        except (TypeError, ValueError, KeyError, AttributeError):
            continue
        for celula, id_turno_base in celulas:
            if celula[1] not in no_mes or celula in originais:
                continue
            parceiro = int(id_b) if celula[0] == int(id_a) else int(id_a)
            originais[celula] = (id_turno_base, parceiro)
    if not originais:
        return origem, pausas
    nova_origem, novas_pausas = dict(origem), dict(pausas)
    for (id_op, dia), (id_turno, parceiro) in originais.items():
        nova_origem.pop((id_op, dia), None)
        novas_pausas.pop((id_op, dia), None)
        if id_turno is None:
            continue
        atual = origem.get((id_op, dia))
        manual = bool(atual[5]) if atual else False
        do_parceiro = origem.get((parceiro, dia))
        if do_parceiro and int(do_parceiro[2]) == id_turno:
            nova_origem[(id_op, dia)] = (id_op, dia, id_turno, do_parceiro[3], do_parceiro[4], manual)
            if (parceiro, dia) in pausas:
                novas_pausas[(id_op, dia)] = pausas[(parceiro, dia)]
        else:
            nova_origem[(id_op, dia)] = (id_op, dia, id_turno, None, None, manual)
    return nova_origem, novas_pausas


def _planejar_pausas(copiados: list[tuple[int, date, date]], pausas_origem: dict, ja_com_pausa: set) -> dict[date, dict[int, list[dict]]]:
    """Pausas a gravar: as do dia de origem correspondente, SÓ nos dias copiados nesta operação e só onde o destino ainda não
    tem pausa. `copiados`: (id_operador, dia_destino, dia_origem). Retorna dia_destino -> id_operador -> pausas."""
    plano: dict[date, dict[int, list[dict]]] = {}
    for id_operador, dia, fonte in copiados:
        pausas = pausas_origem.get((id_operador, fonte))
        if not pausas or (id_operador, dia) in ja_com_pausa:
            continue
        plano.setdefault(dia, {})[id_operador] = pausas
    return plano


def _data_de_origem(destino, origem_por_dia_semana: dict[int, list]):
    """Mesma posição na semana: 1ª segunda do mês novo copia a 1ª segunda do mês de origem, e assim por diante.
    Se o mês novo tem uma 5ª ocorrência que a origem não tem, repete a última da origem."""
    ocorrencias = origem_por_dia_semana.get(destino.weekday()) or []
    if not ocorrencias:
        return None
    return ocorrencias[min((destino.day - 1) // 7, len(ocorrencias) - 1)]


def _http(codigo: int, detalhe: str) -> HTTPException:
    return HTTPException(status_code=codigo, detail=detalhe)


def _situacao_restauro(excluida_em: datetime | None, atualizado_em: datetime | None, agora: datetime) -> dict:
    """Janela de 15 dias para restaurar. A data da exclusão é `excluida_em` (V079); escalas excluídas antes da V079 não a têm e
    usam `atualizado_em` (a exclusão foi a última alteração da linha). Sem nenhuma das duas, não dá para provar a janela: bloqueia."""
    base = excluida_em or atualizado_em
    if base is None:
        return {"excluida_em": None, "prazo_ate": None, "dias_restantes": 0, "restauravel": False}
    limite = base + timedelta(days=JANELA_RESTAURAR_DIAS)
    restantes = (limite - agora).total_seconds() / 86400
    return {"excluida_em": base, "prazo_ate": limite, "dias_restantes": max(0, math.ceil(restantes)), "restauravel": agora <= limite}


class WfmGestaoRepositoryMixin:
    def _wfm_exigir_criar(self, user) -> None:
        if not (wfm_scope.pode_criar_escala(user.perfil) and user.has_permission("wfm.escala.criar")):
            raise _http(status.HTTP_403_FORBIDDEN, "Sem permissão para criar e gerir escalas.")

    def _wfm_operacoes_criacao(self, cursor, user) -> list[dict]:
        """Operações ativas do escopo do usuário: onde ele pode criar uma escala ou para onde pode duplicar uma."""
        cursor.execute("SELECT chave, nome FROM dbo.operacoes WHERE ativo = 1 ORDER BY nome")
        return [
            {"chave": normalize_text(r[0]), "nome": normalize_text(r[1])}
            for r in cursor.fetchall()
            if wfm_scope.pode_ver(user, normalize_text(r[0]))
        ]

    # ------------------------------------------------------------------
    # Lista
    # ------------------------------------------------------------------
    def wfm_gestao_escalas(self, user, ano_mes: str) -> dict:
        """Todas as escalas do escopo do usuário (inclusive inativas) com a situação do mês."""
        ano_mes = _exigir_ano_mes(ano_mes)
        conn = self._connect()
        try:
            cursor = conn.cursor()
            operacoes = self._wfm_operacoes_criacao(cursor, user)
            cursor.execute("SELECT id_tipo, operacao_base, chave, nome, ativo FROM dbo.wfm_tipos_escala ORDER BY nome")
            tipos = [(int(r[0]), normalize_text(r[1]), normalize_text(r[2]), normalize_text(r[3]), bool(r[4])) for r in cursor.fetchall()]
            cursor.execute(
                "SELECT oc.operacao, oc.nome_escala, oc.ativa, c.codigo, oc.excluida FROM dbo.wfm_operacao_config oc "
                "LEFT JOIN dbo.wfm_contratos c ON c.id_contrato = oc.id_contrato"
            )
            config = {normalize_text(r[0]): r for r in cursor.fetchall()}
            excluidas = {chave for chave, r in config.items() if r[4]}
            cursor.execute("SELECT operacao, COUNT(*) FROM dbo.wfm_aprovadores GROUP BY operacao")
            aprovadores = {normalize_text(r[0]): int(r[1]) for r in cursor.fetchall()}
            cursor.execute(
                "SELECT operacao, versao_publicada, fechada, aprov_estado, aprov_motivo FROM dbo.wfm_escalas WHERE ano_mes = ?", (ano_mes,)
            )
            cabs = {normalize_text(r[0]): r for r in cursor.fetchall()}
            cursor.execute("SELECT operacao, COUNT(DISTINCT id_operador) FROM dbo.wfm_escala_itens WHERE ano_mes = ? GROUP BY operacao", (ano_mes,))
            escalados = {normalize_text(r[0]): int(r[1]) for r in cursor.fetchall()}
        finally:
            conn.close()

        itens = []

        def montar(op: dict, chave: str, nome_base: str, ativa: bool, id_tipo: int | None) -> None:
            cfg = config.get(chave)
            cab = cabs.get(chave)
            itens.append({
                "chave": chave,
                "nome": (normalize_text(cfg[1]) if cfg and cfg[1] else "") or nome_base,
                "operacao": op["nome"],
                "operacao_base": op["chave"],
                "principal": id_tipo is None,
                "id_tipo": id_tipo,
                "ativa": ativa,
                "jornada": normalize_text(cfg[3]) if cfg and cfg[3] else None,
                "aprovadores": aprovadores.get(chave, 0),
                "escalados": escalados.get(chave, 0),
                "versao_publicada": int(cab[1]) if cab else 0,
                "fechada": bool(cab[2]) if cab else False,
                "aprovacao": (normalize_text(cab[3]) or "RASCUNHO") if cab else "RASCUNHO",
                "declinada": bool(cab and cab[4]),
            })

        for op in operacoes:
            if op["chave"].upper() not in wfm_scope.OPERACOES_SO_TIPOS and op["chave"] not in excluidas:
                cfg = config.get(op["chave"])
                montar(op, op["chave"], op["nome"], bool(cfg[2]) if cfg else True, None)
            for id_tipo, base, chave, nome, ativo in tipos:
                if base.upper() == op["chave"].upper() and chave not in excluidas:
                    montar(op, chave, nome, ativo, id_tipo)
        pode_criar = wfm_scope.pode_criar_escala(user.perfil) and user.has_permission("wfm.escala.criar")
        return {"itens": itens, "pode_criar": pode_criar, "operacoes_criacao": operacoes if pode_criar else []}

    # ------------------------------------------------------------------
    # Escalas disponíveis para lançar um operador novo (cadastro de usuário)
    # ------------------------------------------------------------------
    @staticmethod
    def _wfm_motivo_mes_bloqueado(item: dict) -> str | None:
        """Mês que a criação de usuário NÃO pode mexer: publicado, fechado ou em/após aprovação. `None` = liberado."""
        if item.get("fechada"):
            return "fechada"
        if int(item.get("versao_publicada") or 0) > 0:
            return "publicada"
        if item.get("aprovacao") in ("EM_APROVACAO", "APROVADA"):
            return "em_aprovacao"
        return None

    def wfm_escalas_para_operador(self, user, operacao: str, *, hoje: date | None = None) -> dict:
        """Escalas ativas da operação (principal + criadas) com turnos de trabalho ativos e o estado do mês corrente e do seguinte.

        Só leitura. O lançamento em si usa `PUT /wfm/escala/itens`, que revalida permissão, escopo, conflitos e limites."""
        operacao = normalize_text(operacao)
        if not operacao:
            raise _http(status.HTTP_400_BAD_REQUEST, "Informe a operação.")
        if not user.has_permission("wfm.escala.editar") or alcance(user.perfil).wfm == PROPRIO:
            return {"hoje": None, "escalas": []}
        if not wfm_scope.pode_ver(user, operacao):
            raise _http(status.HTTP_403_FORBIDDEN, "Esta operação está fora do seu escopo de acesso.")
        hoje = hoje or date.today()
        mes_atual = f"{hoje.year:04d}-{hoje.month:02d}"
        prox = date(hoje.year + (hoje.month == 12), hoje.month % 12 + 1, 1)
        meses = [mes_atual, f"{prox.year:04d}-{prox.month:02d}"]
        por_mes = {m: {i["chave"]: i for i in self.wfm_gestao_escalas(user, m)["itens"]} for m in meses}
        escalas = [i for i in por_mes[mes_atual].values() if i["operacao_base"] == operacao and i["ativa"]]
        if not escalas:
            return {"hoje": hoje.isoformat(), "escalas": []}
        conn = self._connect()
        try:
            cursor = conn.cursor()
            saida = []
            for esc in escalas:
                cursor.execute(
                    "SELECT id_turno, codigo, nome, entrada, saida, weekdays FROM dbo.wfm_turnos "
                    "WHERE operacao = ? AND ativo = 1 AND excluido = 0 AND tipo = 'TRABALHO' AND ISNULL(especial, 0) = 0 ORDER BY codigo",
                    (esc["chave"],),
                )
                turnos = [
                    {
                        "id_turno": int(r[0]), "codigo": normalize_text(r[1]), "nome": normalize_text(r[2]),
                        "entrada": str(r[3])[:5] if r[3] else None, "saida": str(r[4])[:5] if r[4] else None,
                        "weekdays": list(dias_semana.dias_de_texto(r[5])),
                    }
                    for r in cursor.fetchall()
                ]
                if not turnos:
                    continue
                saida.append({
                    "chave": esc["chave"], "nome": esc["nome"], "principal": bool(esc["principal"]), "turnos": turnos,
                    "meses": [
                        {"ano_mes": m, "motivo_bloqueio": self._wfm_motivo_mes_bloqueado(por_mes[m].get(esc["chave"]) or {})}
                        for m in meses
                    ],
                })
        finally:
            conn.close()
        return {"hoje": hoje.isoformat(), "escalas": saida}

    # ------------------------------------------------------------------
    # Criar / excluir / duplicar
    # ------------------------------------------------------------------
    def wfm_criar_escala(self, user, operacao_base: str, nome: str, *, ip: str = "") -> dict:
        self._wfm_exigir_criar(user)
        if not normalize_text(operacao_base):
            raise _http(status.HTTP_400_BAD_REQUEST, "Escolha a operação da escala.")
        return self.wfm_save_tipo_escala(
            user, {"operacao_base": normalize_text(operacao_base), "nome": nome, "descricao": "", "ativo": True}, ip=ip, autorizado=True
        )

    def wfm_excluir_escala(self, user, chave: str, *, ip: str = "") -> dict:
        """Escala criada e sem histórico: apaga de vez. Escala principal da operação ou com histórico (versões publicadas,
        presenças, trocas): exclusão LÓGICA — some das telas e não aceita mais acesso, mas o histórico publicado é preservado."""
        self._wfm_exigir_criar(user)
        conn = self._connect()
        try:
            cursor = conn.cursor()
            chave = self._wfm_exigir_operacao(cursor, user, chave, escrita=True, permitir_inativa=True, escala=True)
            conn.commit()
            row = None
            if wfm_scope.eh_tipo_escala(chave):
                cursor.execute("SELECT id_tipo FROM dbo.wfm_tipos_escala WHERE chave = ?", (chave,))
                row = cursor.fetchone()
        finally:
            conn.close()
        if row:
            try:
                return self.wfm_excluir_tipo_escala(user, int(row[0]), ip=ip, autorizado=True)
            except HTTPException as exc:
                if exc.status_code != status.HTTP_409_CONFLICT:
                    raise
        conn = self._connect()
        try:
            cursor = conn.cursor()
            autor = normalize_text(user.nome) or user.username
            cursor.execute(
                "IF NOT EXISTS (SELECT 1 FROM dbo.wfm_operacao_config WITH (UPDLOCK, HOLDLOCK) WHERE operacao = ?) "
                "INSERT INTO dbo.wfm_operacao_config (operacao, atualizado_por) VALUES (?, ?)",
                (chave, chave, autor),
            )
            self._wfm_garantir_exclusao_em(cursor)
            cursor.execute(
                "UPDATE dbo.wfm_operacao_config SET excluida = 1, ativa = 0, excluida_em = GETDATE(), excluida_por = ?, atualizado_por = ?, atualizado_em = GETDATE() WHERE operacao = ?",
                (autor, autor, chave),
            )
            if wfm_scope.eh_tipo_escala(chave):
                cursor.execute("UPDATE dbo.wfm_tipos_escala SET ativo = 0, atualizado_em = GETDATE() WHERE chave = ?", (chave,))
            self.wfm_audit(cursor, user, operacao=chave, acao="excluir_escala", entidade="tipo_escala", entidade_id=chave,
                           antes={"excluida": False}, depois={"excluida": True, "logica": True}, ip=ip)
            conn.commit()
            return {"success": True, "logica": True}
        finally:
            conn.close()

    # ------------------------------------------------------------------
    # Restaurar escala excluída (janela de 15 dias) — só Tecnologia + chave wfm.escala.restaurar
    # ------------------------------------------------------------------
    def _wfm_exigir_restaurar(self, user) -> None:
        if not (wfm_scope.pode_restaurar_escala(user.perfil) and user.has_permission("wfm.escala.restaurar")):
            raise _http(status.HTTP_403_FORBIDDEN, "Somente a Tecnologia, com a permissão específica, pode restaurar escalas excluídas.")

    @staticmethod
    def _wfm_agora_sql(cursor) -> datetime:
        """Relógio do SQL Server (o mesmo que grava `excluida_em` com GETDATE()): a janela de 15 dias não depende do relógio do app."""
        cursor.execute("SELECT GETDATE()")
        return cursor.fetchone()[0]

    def wfm_escalas_excluidas(self, user, *, agora: datetime | None = None) -> dict:
        """Escalas excluídas (lógica) no escopo do usuário, com a data da exclusão e o prazo para restaurar. Só leitura."""
        self._wfm_exigir_restaurar(user)
        conn = self._connect()
        try:
            cursor = conn.cursor()
            self._wfm_garantir_exclusao_em(cursor)
            agora = agora or self._wfm_agora_sql(cursor)
            cursor.execute(
                "SELECT oc.operacao, oc.nome_escala, oc.excluida_em, oc.excluida_por, oc.atualizado_em, t.nome, t.operacao_base, o.nome "
                "FROM dbo.wfm_operacao_config oc LEFT JOIN dbo.wfm_tipos_escala t ON t.chave = oc.operacao "
                "LEFT JOIN dbo.operacoes o ON o.chave = ISNULL(t.operacao_base, oc.operacao) WHERE oc.excluida = 1 ORDER BY oc.operacao"
            )
            itens = []
            for r in cursor.fetchall():
                chave = normalize_text(r[0])
                if not wfm_scope.pode_ver(user, chave):
                    continue
                sit = _situacao_restauro(r[2], r[4], agora)
                nome_operacao = normalize_text(r[7]) or wfm_scope.operacao_base(chave)
                nome = normalize_text(r[5]) or normalize_text(r[1]) or nome_operacao
                itens.append({
                    "chave": chave, "nome": f"{nome_operacao} · {nome}" if wfm_scope.eh_tipo_escala(chave) else nome_operacao,
                    "operacao_base": wfm_scope.operacao_base(chave), "excluida_por": normalize_text(r[3]) or None,
                    "excluida_em": sit["excluida_em"].isoformat() if sit["excluida_em"] else None,
                    "prazo_ate": sit["prazo_ate"].isoformat() if sit["prazo_ate"] else None,
                    "dias_restantes": sit["dias_restantes"], "restauravel": sit["restauravel"],
                    "data_aproximada": r[2] is None,  # excluída antes da V079: data = última alteração da linha
                })
            return {"itens": itens, "janela_dias": JANELA_RESTAURAR_DIAS}
        finally:
            conn.close()

    def wfm_restaurar_escala(self, user, chave: str, *, ip: str = "", agora: datetime | None = None) -> dict:
        """Desfaz a exclusão lógica: excluida=0, ativa=1 e (escala criada) tipo ativo=1. Só dentro de 15 dias da exclusão; nenhum dado
        histórico (itens, versões, presenças, trocas) é tocado. Auditado (`restaurar_escala`)."""
        self._wfm_exigir_restaurar(user)
        chave = normalize_text(chave)
        if not chave:
            raise _http(status.HTTP_400_BAD_REQUEST, "Informe a escala.")
        if not wfm_scope.pode_ver(user, chave):
            raise _http(status.HTTP_403_FORBIDDEN, "Esta operação está fora do seu escopo de acesso.")
        conn = self._connect()
        try:
            cursor = conn.cursor()
            self._wfm_garantir_exclusao_em(cursor)
            agora = agora or self._wfm_agora_sql(cursor)
            cursor.execute("SELECT excluida, excluida_em, atualizado_em FROM dbo.wfm_operacao_config WHERE operacao = ?", (chave,))
            cfg = cursor.fetchone()
            if not cfg:
                raise _http(status.HTTP_404_NOT_FOUND, "Escala não encontrada.")
            if not bool(cfg[0]):
                raise _http(status.HTTP_409_CONFLICT, "Esta escala não está excluída.")
            sit = _situacao_restauro(cfg[1], cfg[2], agora)
            if not sit["restauravel"]:
                prazo = sit["prazo_ate"].strftime("%d/%m/%Y") if sit["prazo_ate"] else None
                raise _http(
                    status.HTTP_409_CONFLICT,
                    f"O prazo de {JANELA_RESTAURAR_DIAS} dias para restaurar esta escala terminou" + (f" em {prazo}." if prazo else ".")
                    + " Ela segue disponível apenas para consulta de histórico.",
                )
            cursor.execute("SELECT ativo FROM dbo.operacoes WHERE chave = ?", (wfm_scope.operacao_base(chave),))
            op = cursor.fetchone()
            if not op or not bool(op[0]):
                raise _http(status.HTTP_409_CONFLICT, "A operação desta escala está inativa ou não existe: reative-a antes de restaurar a escala.")
            if wfm_scope.eh_tipo_escala(chave):
                cursor.execute("SELECT nome, operacao_base FROM dbo.wfm_tipos_escala WHERE chave = ?", (chave,))
                tipo = cursor.fetchone()
                if not tipo:
                    raise _http(status.HTTP_404_NOT_FOUND, "Tipo de escala não encontrado.")
                cursor.execute(
                    "SELECT TOP 1 1 FROM dbo.wfm_tipos_escala t WHERE t.nome = ? AND t.operacao_base = ? AND t.chave <> ? "
                    "AND NOT EXISTS (SELECT 1 FROM dbo.wfm_operacao_config oc WHERE oc.operacao = t.chave AND oc.excluida = 1)",
                    (normalize_text(tipo[0]), normalize_text(tipo[1]), chave),
                )
                if cursor.fetchone():
                    raise _http(status.HTTP_409_CONFLICT, "Já existe uma escala ativa com este nome nesta operação: renomeie-a antes de restaurar esta.")
            autor = normalize_text(user.nome) or user.username
            cursor.execute(
                "UPDATE dbo.wfm_operacao_config SET excluida = 0, ativa = 1, excluida_em = NULL, excluida_por = NULL, atualizado_por = ?, atualizado_em = GETDATE() "
                "WHERE operacao = ? AND excluida = 1",
                (autor, chave),
            )
            if cursor.rowcount == 0:  # outra pessoa restaurou entre a leitura e o UPDATE: nada gravado, sem auditoria
                conn.rollback()
                raise _http(status.HTTP_409_CONFLICT, "Esta escala já foi restaurada.")
            if wfm_scope.eh_tipo_escala(chave):
                cursor.execute("UPDATE dbo.wfm_tipos_escala SET ativo = 1, atualizado_em = GETDATE() WHERE chave = ?", (chave,))
            self.wfm_audit(
                cursor, user, operacao=chave, acao="restaurar_escala", entidade="tipo_escala", entidade_id=chave,
                antes={"excluida": True, "excluida_em": sit["excluida_em"].isoformat() if sit["excluida_em"] else None},
                depois={"excluida": False, "ativa": True}, ip=ip,
            )
            conn.commit()
            return {"success": True, "chave": chave}
        finally:
            conn.close()

    def _wfm_meses_fechados(self, cursor, operacao: str, ano_mes: str) -> set[str]:
        """Meses fechados da escala entre o mês seguinte a `ano_mes` e o limite de destino (mesma coluna `fechada` do WFM)."""
        cursor.execute(
            "SELECT ano_mes FROM dbo.wfm_escalas WHERE operacao = ? AND fechada = 1 AND ano_mes > ? AND ano_mes <= ?",
            (operacao, ano_mes, _somar_meses(ano_mes, MESES_DESTINO_MAX)),
        )
        return {normalize_text(r[0]) for r in cursor.fetchall()}

    def _wfm_plano_duplicar_mes(self, cursor, user, operacao: str, ano_mes: str, destino_mes: str) -> dict:
        """Lê origem/destino e monta o plano da cópia (mesmo cálculo para a prévia e para a gravação)."""
        cursor.execute(
            "SELECT id_operador, data, id_turno, entrada_ajuste, saida_ajuste, manual FROM dbo.wfm_escala_itens WHERE operacao = ? AND ano_mes = ?",
            (operacao, ano_mes),
        )
        origem = {(int(r[0]), r[1]): r for r in cursor.fetchall()}
        # A duplicação parte da escala ORIGINAL: desconsidera as trocas aprovadas (as desfeitas já voltaram na própria escala).
        dias = dias_do_mes(ano_mes)
        cursor.execute(
            "SELECT id_solicitante, id_alvo, base_json FROM dbo.wfm_trocas WHERE operacao = ? AND estado = ? "
            "AND ((data_a BETWEEN ? AND ?) OR (data_b BETWEEN ? AND ?)) ORDER BY decidido_em, criado_em, id_troca",
            (operacao, regras_trocas.APROVADA, dias[0], dias[-1], dias[0], dias[-1]),
        )
        trocas = []
        for r in cursor.fetchall():
            try:
                base = json.loads(r[2] or "[]")
            except ValueError:
                base = []
            trocas.append((int(r[0]), int(r[1]), base if isinstance(base, list) else []))
        origem, pausas_origem = _desfazer_trocas(origem, self._wfm_pausas_do_mes(cursor, operacao, ano_mes), trocas, dias)
        cursor.execute("SELECT id_operador, data FROM dbo.wfm_escala_itens WHERE operacao = ? AND ano_mes = ?", (operacao, destino_mes))
        ocupados = {(int(r[0]), r[1]) for r in cursor.fetchall()}
        cursor.execute("SELECT id_turno FROM dbo.wfm_turnos WHERE operacao = ? AND ativo = 1", (operacao,))
        turnos_ativos = {int(r[0]) for r in cursor.fetchall()}
        validos = {op["id_usuario"] for op in self._wfm_todos_operadores(cursor, operacao)}
        # Turnover (V081): quem tem X antes do mês de destino não entra (X futura: ainda Ativo, mas já desligado naquele mês).
        validos -= set(desligamentos_da_operacao(cursor, wfm_scope.operacao_base(operacao), dias_do_mes(destino_mes)[0] - timedelta(days=1)))
        if alcance(user.perfil).wfm == EQUIPE:
            validos &= set(self._wfm_equipe_ids(cursor, user.id_usuario, operacao))
        return {
            "origem_vazia": not origem,
            "copias": _planejar_copia(origem, ocupados, turnos_ativos, validos, ano_mes, destino_mes),
            # Dias do destino que já têm lançamento (no escopo do usuário): ficam como estão.
            "dias_lancados": len({d for (i, d) in ocupados if i in validos}),
            "pausas_origem": pausas_origem,  # pausas da escala original (sem as trocas)
        }

    def _wfm_pausas_do_mes(self, cursor, operacao: str, ano_mes: str) -> dict[tuple[int, date], list[dict]]:
        """Pausas programadas (DESCANSO/REFEICAO) do mês: (id_operador, data) -> pausas em ordem."""
        dias = dias_do_mes(ano_mes)
        cursor.execute(
            "SELECT id_operador, data, ordem, tipo, inicio, duracao_min, origem FROM dbo.wfm_pausas "
            "WHERE operacao = ? AND data >= ? AND data <= ? ORDER BY id_operador, data, ordem",
            (operacao, dias[0], dias[-1]),
        )
        saida: dict[tuple[int, date], list[dict]] = {}
        for r in cursor.fetchall():
            tipo = normalize_text(r[3]).upper()
            if tipo not in TIPOS_PAUSA_PROGRAMADA:
                continue
            dia = r[1] if isinstance(r[1], date) else date.fromisoformat(str(r[1])[:10])
            saida.setdefault((int(r[0]), dia), []).append(
                {"ordem": int(r[2]), "tipo": tipo, "inicio": normalize_text(r[4]), "duracao_min": int(r[5]), "origem": normalize_text(r[6]) or "AUTO"}
            )
        return saida

    def wfm_previa_duplicar_escala_mes(self, user, chave: str, ano_mes: str, ano_mes_destino: str | None = None) -> dict:
        """Prévia da janela "Duplicar escala para outro mês": meses de destino permitidos (até 12 à frente, sem os fechados),
        quantos colaboradores seriam copiados, quantos dias do destino já estão lançados e se a origem tem pausas."""
        self._wfm_exigir_criar(user)
        ano_mes = _exigir_ano_mes(ano_mes)
        conn = self._connect()
        try:
            cursor = conn.cursor()
            operacao = self._wfm_exigir_operacao(cursor, user, chave, escrita=True, escala=True)
            conn.commit()
            fechados = self._wfm_meses_fechados(cursor, operacao, ano_mes)
            permitidos = _meses_destino(ano_mes, fechados)
            if normalize_text(ano_mes_destino):
                destino = _validar_destino(ano_mes, normalize_text(ano_mes_destino), fechados)
            else:
                destino = permitidos[0] if permitidos else None
            plano = self._wfm_plano_duplicar_mes(cursor, user, operacao, ano_mes, destino) if destino else None
            pausas = plano["pausas_origem"] if plano and plano["copias"] else {}
        finally:
            conn.close()
        copias = plano["copias"] if plano else []
        return {
            "ano_mes": ano_mes,
            "ano_mes_destino": destino,
            "meses_destino": permitidos,
            "origem_vazia": plano["origem_vazia"] if plano else False,
            "colaboradores": len({item["id_operador"] for item, _ in copias}),
            "dias_a_copiar": len(copias),
            "dias_lancados_destino": plano["dias_lancados"] if plano else 0,
            "tem_pausas_origem": any((item["id_operador"], fonte) in pausas for item, fonte in copias),
        }

    def wfm_duplicar_escala_mes(
        self, user, chave: str, ano_mes: str, *, ano_mes_destino: str | None = None, manter_pausas: bool = False, ip: str = ""
    ) -> dict:
        """Copia a escala do mês para outro mês posterior (padrão: o seguinte; no máximo 12 à frente; nunca para mês fechado):
        mesmos colaboradores, turnos e horários combinados, alinhados por dia da semana. Não sobrescreve o que já foi lançado
        no destino e não copia presenças nem horas extras. Com `manter_pausas`, copia as pausas programadas do dia de origem
        correspondente SÓ para os dias que receberam cópia agora e só onde o destino ainda não tem pausa."""
        self._wfm_exigir_criar(user)
        ano_mes = _exigir_ano_mes(ano_mes)
        conn = self._connect()
        try:
            cursor = conn.cursor()
            operacao = self._wfm_exigir_operacao(cursor, user, chave, escrita=True, escala=True)
            conn.commit()
            fechados = self._wfm_meses_fechados(cursor, operacao, ano_mes)
            destino_mes = _validar_destino(ano_mes, normalize_text(ano_mes_destino) or _mes_seguinte(ano_mes), fechados)
            plano = self._wfm_plano_duplicar_mes(cursor, user, operacao, ano_mes, destino_mes)
        finally:
            conn.close()
        if plano["origem_vazia"]:
            raise _http(status.HTTP_422_UNPROCESSABLE_ENTITY, "A escala deste mês não tem colaboradores escalados para copiar.")
        copias = plano["copias"]
        if not copias:
            raise _http(status.HTTP_409_CONFLICT, "Nada a copiar: o mês de destino já está preenchido ou os turnos/colaboradores não estão mais ativos.")

        # Em lotes por colaborador (limite de 1500 alterações por gravação). `gravados` = (id, dia destino, dia origem) dos lotes
        # que de fato foram gravados: as pausas só vão para esses dias.
        copiadas = 0
        gravados: list[tuple[int, date, date]] = []
        lote: list[tuple[dict, date]] = []
        falha: HTTPException | None = None

        def gravar(itens_lote: list[tuple[dict, date]]) -> int:
            r = self.wfm_salvar_itens(user, operacao, destino_mes, [i for i, _ in itens_lote], ip=ip)
            gravados.extend((i["id_operador"], date.fromisoformat(i["data"]), fonte) for i, fonte in itens_lote)
            return r["alteradas"]

        try:
            for id_operador in sorted({i["id_operador"] for i, _ in copias}):
                do_operador = [c for c in copias if c[0]["id_operador"] == id_operador]
                if lote and len(lote) + len(do_operador) > 1000:
                    copiadas += gravar(lote)
                    lote = []
                lote += do_operador
            if lote:
                copiadas += gravar(lote)
        except HTTPException as exc:
            if not gravados:
                raise
            falha = exc  # lote anterior já gravado: copia as pausas dele e devolve o erro depois

        pausas_copiadas = pausas_ignoradas = 0
        conn = self._connect()
        try:
            cursor = conn.cursor()
            if manter_pausas and gravados:
                pausas_copiadas, pausas_ignoradas = self._wfm_copiar_pausas_duplicadas(
                    cursor, user, operacao, ano_mes, destino_mes, gravados, pausas_origem=plano["pausas_origem"]
                )
            self.wfm_audit(
                cursor, user, operacao=operacao, acao="duplicar_escala_mes", entidade="escala", entidade_id=f"{ano_mes}>{destino_mes}",
                antes={"origem": ano_mes},
                depois={"destino": destino_mes, "manter_pausas": bool(manter_pausas), "dias_copiados": len(gravados),
                        "colaboradores": len({g[0] for g in gravados}), "pausas_copiadas": pausas_copiadas, "pausas_ignoradas": pausas_ignoradas,
                        "parcial": falha is not None},
                ip=ip,
            )
            conn.commit()
        finally:
            conn.close()
        if falha is not None:
            parte = len({g[0] for g in gravados})
            raise _http(falha.status_code, f"{falha.detail} A cópia foi parcial: {parte} colaborador(es) já foram copiados. "
                                           "Tente de novo para copiar o restante; o que já foi copiado não é alterado.")
        return {
            "success": True, "ano_mes": destino_mes, "dias_copiados": copiadas, "colaboradores": len({g[0] for g in gravados}),
            "manter_pausas": bool(manter_pausas), "pausas_copiadas": pausas_copiadas, "pausas_ignoradas": pausas_ignoradas,
        }

    def _wfm_copiar_pausas_duplicadas(
        self, cursor, user, operacao: str, ano_mes: str, destino_mes: str, gravados, *, pausas_origem: dict | None = None
    ) -> tuple[int, int]:
        """Grava no destino as pausas do dia de origem correspondente (mesmo horário). Nunca apaga nem substitui pausa existente;
        a pausa que não cabe no turno do dia de destino é ignorada (mesma validação de wfm_aplicar_pausas).
        `pausas_origem`: pausas da escala original (sem as trocas), vindas do plano da duplicação."""
        if pausas_origem is None:
            pausas_origem = self._wfm_pausas_do_mes(cursor, operacao, ano_mes)
        ja_com_pausa = set(self._wfm_pausas_do_mes(cursor, operacao, destino_mes))
        plano = _planejar_pausas(gravados, pausas_origem, ja_com_pausa)
        autor = normalize_text(user.nome) or user.username
        copiadas = ignoradas = 0
        for dia in sorted(plano):
            escalados = self._wfm_escalados_do_dia(cursor, operacao, dia)
            for id_op, pausas in sorted(plano[dia].items()):
                turno = escalados.get(id_op)
                if not turno:
                    ignoradas += 1
                    continue
                ini, fim = regras_pausas.janela_do_turno(turno["entrada"], turno["saida"])
                prog = [regras_pausas.PausaProgramada(p["ordem"], p["tipo"], regras_pausas.desenrolar(p["inicio"], ini), p["duracao_min"]) for p in pausas]
                if regras_pausas.validar_pausas_do_operador(prog, ini, fim):
                    ignoradas += 1
                    continue
                for p in pausas:
                    cursor.execute(
                        "INSERT INTO dbo.wfm_pausas (operacao, id_operador, data, ordem, tipo, inicio, duracao_min, atualizado_por, origem) "
                        "SELECT ?, ?, ?, ?, ?, ?, ?, ?, ? WHERE NOT EXISTS "
                        "(SELECT 1 FROM dbo.wfm_pausas WHERE operacao = ? AND id_operador = ? AND data = ? AND ordem = ?)",
                        (operacao, id_op, dia, p["ordem"], p["tipo"], p["inicio"], p["duracao_min"], autor, p["origem"],
                         operacao, id_op, dia, p["ordem"]),
                    )
                    copiadas += max(int(cursor.rowcount or 0), 0)
        return copiadas, ignoradas

    def wfm_duplicar_escala(self, user, chave: str, operacao_destino: str, nome: str = "", *, ip: str = "") -> dict:
        """Cria uma escala nova (na mesma operação ou em outra do escopo do usuário) com o nome, aprovadores,
        jornada padrão e turnos de trabalho da original. Não copia colaboradores nem lançamentos."""
        self._wfm_exigir_criar(user)
        operacao_destino = normalize_text(operacao_destino)
        if not wfm_scope.pode_ver(user, operacao_destino):
            raise _http(status.HTTP_403_FORBIDDEN, "A operação de destino está fora do seu escopo de acesso.")
        conn = self._connect()
        try:
            cursor = conn.cursor()
            origem = self._wfm_exigir_operacao(cursor, user, chave)
            conn.commit()
            nome_origem = self._wfm_nome_escala(cursor, origem)
            if not nome_origem:
                if wfm_scope.eh_tipo_escala(origem):
                    cursor.execute("SELECT nome FROM dbo.wfm_tipos_escala WHERE chave = ?", (origem,))
                else:
                    cursor.execute("SELECT nome FROM dbo.operacoes WHERE chave = ?", (origem,))
                linha = cursor.fetchone()
                nome_origem = normalize_text(linha[0]) if linha else origem
            aprov_origem = self._wfm_aprovadores(cursor, origem)
            cursor.execute("SELECT c.codigo FROM dbo.wfm_operacao_config oc JOIN dbo.wfm_contratos c ON c.id_contrato = oc.id_contrato WHERE oc.operacao = ?", (origem,))
            linha = cursor.fetchone()
            jornada_codigo = normalize_text(linha[0]) if linha else None
            cursor.execute(
                "SELECT t.codigo, t.nome, t.tipo, t.cor, t.entrada, t.saida, t.pausas_json, t.ativo, c.codigo FROM dbo.wfm_turnos t "
                "LEFT JOIN dbo.wfm_contratos c ON c.id_contrato = t.id_contrato WHERE t.operacao = ? AND t.tipo = 'TRABALHO' AND t.excluido = 0",
                (origem,),
            )
            turnos = cursor.fetchall()
        finally:
            conn.close()

        nome_novo = normalize_text(nome) or nome_origem
        if normalize_text(operacao_destino) == wfm_scope.operacao_base(origem) and not normalize_text(nome):
            nome_novo = f"{nome_origem} (cópia)"
        criada = self.wfm_save_tipo_escala(
            user, {"operacao_base": operacao_destino, "nome": nome_novo, "descricao": "", "ativo": True}, ip=ip, autorizado=True
        )
        destino = criada["chave"]

        conn = self._connect()
        try:
            cursor = conn.cursor()
            destino = self._wfm_exigir_operacao(cursor, user, destino, escrita=True)
            autor = normalize_text(user.nome) or user.username
            cursor.execute("SELECT id_contrato, codigo FROM dbo.wfm_contratos WHERE operacao = ?", (destino,))
            contratos_destino = {normalize_text(r[1]): int(r[0]) for r in cursor.fetchall()}
            copiados = 0
            for codigo, nome_t, tipo, cor, entrada, saida, pausas_json, ativo, contrato_codigo in turnos:
                cursor.execute("SELECT 1 FROM dbo.wfm_turnos WHERE operacao = ? AND codigo = ? AND excluido = 0", (destino, normalize_text(codigo)))
                if cursor.fetchone():
                    continue
                cursor.execute(
                    "INSERT INTO dbo.wfm_turnos (operacao, codigo, nome, tipo, cor, entrada, saida, pausas_json, ativo, id_contrato, atualizado_por) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (destino, normalize_text(codigo), nome_t, tipo, cor, entrada, saida, pausas_json, 1 if ativo else 0,
                     contratos_destino.get(normalize_text(contrato_codigo)) if contrato_codigo else None, autor),
                )
                copiados += 1
            validos = {c["id_usuario"] for c in self._wfm_candidatos_aprovador(cursor, destino)}
            usuarios = [u for u in aprov_origem["usuarios"] if u in validos]
            cursor.execute(
                "IF NOT EXISTS (SELECT 1 FROM dbo.wfm_operacao_config WHERE operacao = ?) INSERT INTO dbo.wfm_operacao_config (operacao, atualizado_por) VALUES (?, ?)",
                (destino, destino, autor),
            )
            cursor.execute(
                "UPDATE dbo.wfm_operacao_config SET nome_escala = ?, id_contrato = ?, atualizado_por = ?, atualizado_em = GETDATE() WHERE operacao = ?",
                (nome_novo, contratos_destino.get(jornada_codigo) if jornada_codigo else None, autor, destino),
            )
            for valor in aprov_origem["perfis"]:
                cursor.execute("INSERT INTO dbo.wfm_aprovadores (operacao, tipo, valor, atualizado_por) VALUES (?, 'PERFIL', ?, ?)", (destino, valor, autor))
            for valor in usuarios:
                cursor.execute("INSERT INTO dbo.wfm_aprovadores (operacao, tipo, valor, atualizado_por) VALUES (?, 'USUARIO', ?, ?)", (destino, str(valor), autor))
            self.wfm_audit(
                cursor, user, operacao=destino, acao="duplicar_escala", entidade="tipo_escala", entidade_id=destino,
                antes={"origem": origem}, depois={"destino": destino, "nome": nome_novo, "turnos": copiados, "aprovadores": len(aprov_origem["perfis"]) + len(usuarios)}, ip=ip,
            )
            conn.commit()
            return {"success": True, "chave": destino, "nome": nome_novo, "turnos_copiados": copiados}
        finally:
            conn.close()

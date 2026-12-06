"""Atribuir FÉRIAS a um operador (janela de resumo do operador, tela Equipes — etapa 7). Mixin do DatabaseRepository.

Mecanismo (o mais simples que reflete na escala e no Diário, sem tabela nova):
  1. ESCALA: cada dia de férias (da data de saída até a VÉSPERA da data de volta) vira um item de `wfm_escala_itens` da escala do
     operador com o turno do tipo FÉRIAS já cadastrado nela (nada é criado: sem turno de férias, 422 orienta o cadastro). Dia de
     trabalho/folga que já existia é substituído (e vai para a auditoria); horário combinado do dia deixa de valer.
  2. PRESENÇA/DIÁRIO: o mesmo dia ganha o lançamento `FERIAS` em `wfm_presencas` (status de sistema, categoria AUSENCIA_PLANEJADA):
     o Diário/ABS conta como "férias" (não é falta e não entra nos escalados) e os relatórios como "outras ausências". Dia que já
     tem presença/falta/atestado/TO lançado NÃO é sobrescrito: 409 com as datas (o supervisor corrige antes). Folga/DO/FB lançados
     viram férias.
Mesmas travas de `wfm_salvar_itens`: permissão `wfm.escala.editar`, escopo (Supervisor só a equipe; conflito de interesse), escala
ativa, período FECHADO só com `wfm.escala.corrigir_fechada` + justificativa, escala EM APROVAÇÃO = 409, trocas em aberto sobre os
dias são invalidadas, tudo numa transação e auditado (`wfm_auditoria`, ação `atribuir_ferias`).
Escala já publicada: vale como em `wfm_salvar_itens` (edita o rascunho; vale na versão publicada só depois de nova publicação).
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime
from typing import Any

from fastapi import HTTPException, status

from ..services import equipe_operador as eo
from ..services.helpers import normalize_text

TIPO_FERIAS = "FERIAS"
OBSERVACAO_FERIAS = "Férias atribuídas pela janela do operador."
# Únicos status de presença que viram férias (ausências planejadas de sistema). Qualquer outro, diferente de FERIAS, dá 409.
CONVERTIVEIS = ("FOLGA", "DAY_OFF", "FOLGA_COMP_BH")


def _http(codigo: int, detalhe: Any) -> HTTPException:
    return HTTPException(status_code=codigo, detail=detalhe)


def _data(valor: Any, rotulo: str) -> date:
    try:
        return date.fromisoformat(str(valor)[:10])
    except ValueError:
        raise _http(status.HTTP_400_BAD_REQUEST, f"{rotulo} inválida (AAAA-MM-DD).") from None


def _br(d: date) -> str:
    return d.strftime("%d/%m/%Y")


class EquipesFeriasRepositoryMixin:
    def eqo_atribuir_ferias(
        self, user, id_operador: int, data_saida: Any, data_volta: Any, *, operacao: str = "", id_turno: int | None = None,
        justificativa: str = "", ip: str = "",
    ) -> dict:
        self._wfm_exigir_chave(user, "wfm.escala.editar")
        saida, volta = _data(data_saida, "Data de saída"), _data(data_volta, "Data de volta")
        try:
            dias = eo.dias_de_ferias(saida, volta)
        except ValueError as exc:
            raise _http(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc
        justificativa = normalize_text(justificativa)
        conn = self._connect()
        try:
            cursor = conn.cursor()
            op = self._eqo_carregar_operador(cursor, user, id_operador)
            id_operador = op["id_usuario"]
            operacao = normalize_text(operacao)
            if not operacao:
                cursor.execute(
                    "SELECT operacao, COUNT(*) FROM dbo.wfm_escala_itens WHERE id_operador = ? AND ano_mes = ? GROUP BY operacao",
                    (id_operador, f"{saida.year}-{saida.month:02d}"),
                )
                por_escala = sorted(((normalize_text(r[0]), int(r[1])) for r in cursor.fetchall()), key=lambda x: (-x[1], x[0]))
                operacao = por_escala[0][0] if por_escala else (op["operacoes"][0] if len(op["operacoes"]) == 1 else "")
                if not operacao:
                    raise _http(status.HTTP_422_UNPROCESSABLE_ENTITY, "Informe a escala do operador para atribuir as férias.")
            operacao = self._wfm_exigir_operacao(cursor, user, operacao, escrita=True, escala=True)
            if id_operador not in {o["id_usuario"] for o in self._wfm_todos_operadores(cursor, operacao)}:
                raise _http(status.HTTP_409_CONFLICT, "O operador não participa desta escala (ou não está ativo).")
            self._wfm_exigir_edicao_do_operador(cursor, user, operacao, id_operador)

            # Turno de férias da escala: nada é criado aqui (dado mestre).
            cursor.execute(
                "SELECT id_turno, codigo FROM dbo.wfm_turnos WHERE operacao = ? AND tipo = ? AND ativo = 1 AND excluido = 0 ORDER BY id_turno",
                (operacao, TIPO_FERIAS),
            )
            turnos_ferias = [(int(r[0]), normalize_text(r[1])) for r in cursor.fetchall()]
            if not turnos_ferias:
                raise _http(
                    status.HTTP_422_UNPROCESSABLE_ENTITY,
                    "Esta escala não tem turno do tipo Férias. Cadastre um em Turnos e Plantões > Cadastros (tipo Férias) e tente de novo.",
                )
            if id_turno is not None:
                escolhido = next((t for t in turnos_ferias if t[0] == int(id_turno)), None)
                if escolhido is None:
                    raise _http(status.HTTP_422_UNPROCESSABLE_ENTITY, "O turno informado não é um turno de Férias ativo desta escala.")
            else:
                escolhido = turnos_ferias[0]
            id_turno_ferias, codigo_ferias = escolhido

            # Período: fechado / em aprovação (mesma regra de wfm_salvar_itens), por mês tocado.
            meses: dict[str, list[date]] = defaultdict(list)
            for d in dias:
                meses[f"{d.year}-{d.month:02d}"].append(d)
            publicados = []
            for ano_mes in meses:
                cab = self._wfm_cabecalho(cursor, operacao, ano_mes, criar=True)
                if cab["fechada"]:
                    if not user.has_permission("wfm.escala.corrigir_fechada"):
                        raise _http(status.HTTP_403_FORBIDDEN, f"Período {ano_mes} fechado: somente o Gestor/RH corrige.")
                    if not justificativa:
                        raise _http(status.HTTP_422_UNPROCESSABLE_ENTITY, "Informe a justificativa da correção após o fechamento.")
                elif cab["aprovacao"]["estado"] == "EM_APROVACAO":
                    raise _http(status.HTTP_409_CONFLICT, f"A escala de {ano_mes} está em aprovação: cancele o envio ou aguarde a decisão para atribuir férias.")
                if int(cab["versao_publicada"] or 0) > 0:
                    publicados.append(ano_mes)

            # Conflitos de presença (todas as escalas do operador) e desligamento.
            registros, _catalogos = self._eqo_presencas(cursor, id_operador, dias[0], dias[-1])
            conflitos = sorted(r["data"] for r in registros if r["status"] != TIPO_FERIAS and r["status"] not in CONVERTIVEIS)
            if conflitos:
                amostra = ", ".join(_br(d) for d in conflitos[:5]) + ("…" if len(conflitos) > 5 else "")
                raise _http(
                    status.HTTP_409_CONFLICT,
                    f"Há lançamento de presença que não é folga/Day Off/Folga BH em {len(conflitos)} dia(s) do período ({amostra}). "
                    "Corrija na Presença antes de atribuir as férias.",
                )
            if self._wfm_turnover_herdado(cursor, operacao, dias[0], dias[-1], [id_operador]):
                raise _http(status.HTTP_409_CONFLICT, "O operador está desligado (Turnover) em parte do período: não é possível atribuir férias.")
            ja_ferias = {r["data"] for r in registros if r["status"] == TIPO_FERIAS and normalize_text(r["operacao"]) == operacao}
            # Presenças que serão convertidas (desta escala): vão para a auditoria com o status e o autor originais.
            convertidas: dict[str, list[dict]] = defaultdict(list)
            for r in sorted(registros, key=lambda x: x["data"]):
                if r["status"] in CONVERTIVEIS and normalize_text(r["operacao"]) == operacao:
                    convertidas[f"{r['data'].year}-{r['data'].month:02d}"].append(
                        {"data": r["data"].isoformat(), "status": r["status"], "lancado_por": r["lancado_por"]})

            # Itens atuais do período nesta escala (vão ser substituídos) e avisos sobre as outras escalas.
            modelos = self._wfm_turnos_modelo(cursor, operacao)
            cursor.execute(
                "SELECT id_item, data, id_turno FROM dbo.wfm_escala_itens WHERE operacao = ? AND id_operador = ? AND data BETWEEN ? AND ?",
                (operacao, id_operador, dias[0], dias[-1]),
            )
            atuais = {(r[1].date() if isinstance(r[1], datetime) else r[1]): (int(r[0]), int(r[2])) for r in cursor.fetchall()}
            cursor.execute(
                "SELECT i.operacao, COUNT(*) FROM dbo.wfm_escala_itens i JOIN dbo.wfm_turnos t ON t.id_turno = i.id_turno "
                "WHERE i.id_operador = ? AND i.data BETWEEN ? AND ? AND i.operacao <> ? AND t.tipo = 'TRABALHO' GROUP BY i.operacao",
                (id_operador, dias[0], dias[-1], operacao),
            )
            avisos = [
                f"O operador ainda tem {int(n)} dia(s) de trabalho na escala {normalize_text(o)} dentro do período: ajuste lá se for o caso."
                for o, n in cursor.fetchall()
            ]

            autor = normalize_text(user.nome) or user.username
            criados = substituidos = 0
            substituicoes: dict[str, list[dict]] = defaultdict(list)
            for d in dias:
                ano_mes = f"{d.year}-{d.month:02d}"
                atual = atuais.get(d)
                if atual and atual[1] == id_turno_ferias:
                    pass  # já é férias neste dia
                elif atual:
                    cursor.execute(
                        "UPDATE dbo.wfm_escala_itens SET id_turno = ?, versao_linha = versao_linha + 1, atualizado_por = ?, atualizado_em = GETDATE(), "
                        "ano_mes = ?, entrada_ajuste = NULL, saida_ajuste = NULL, manual = 0 WHERE id_item = ?",
                        (id_turno_ferias, autor, ano_mes, atual[0]),
                    )
                    substituidos += 1
                    substituicoes[ano_mes].append({"data": d.isoformat(), "codigo": modelos[atual[1]].codigo if atual[1] in modelos else str(atual[1])})
                    self._wfm_invalidar_trocas(cursor, user, operacao, id_operador, d)
                else:
                    cursor.execute(
                        "INSERT INTO dbo.wfm_escala_itens (operacao, ano_mes, id_operador, data, id_turno, atualizado_por, manual) VALUES (?, ?, ?, ?, ?, ?, 0)",
                        (operacao, ano_mes, id_operador, d, id_turno_ferias, autor),
                    )
                    criados += 1
                    self._wfm_invalidar_trocas(cursor, user, operacao, id_operador, d)
                # Presença FERIAS (Diário/ABS): insere ou converte folga/DO/FB; o que bloqueia já foi barrado acima.
                cursor.execute(
                    "IF EXISTS (SELECT 1 FROM dbo.wfm_presencas WITH (UPDLOCK, HOLDLOCK) WHERE operacao = ? AND id_operador = ? AND data = ?) "
                    "UPDATE dbo.wfm_presencas SET status = ?, observacao = ?, lancado_por = ?, atualizado_em = GETDATE() "
                    "WHERE operacao = ? AND id_operador = ? AND data = ? AND status IN (?, ?, ?) "
                    "ELSE INSERT INTO dbo.wfm_presencas (operacao, id_operador, data, status, observacao, lancado_por) VALUES (?, ?, ?, ?, ?, ?)",
                    (operacao, id_operador, d, TIPO_FERIAS, OBSERVACAO_FERIAS, autor, operacao, id_operador, d, *CONVERTIVEIS,
                     operacao, id_operador, d, TIPO_FERIAS, OBSERVACAO_FERIAS, autor),
                )
            for ano_mes, lista in meses.items():
                cursor.execute("UPDATE dbo.wfm_escalas SET atualizado_em = GETDATE() WHERE operacao = ? AND ano_mes = ?", (operacao, ano_mes))
                self.wfm_audit(
                    cursor, user, operacao=operacao, acao="atribuir_ferias", entidade="escala_item", entidade_id=f"{id_operador}:{lista[0].isoformat()}",
                    antes={"dias_substituidos": substituicoes.get(ano_mes, []), "presencas_convertidas": convertidas.get(ano_mes, [])},
                    depois={"turno": codigo_ferias, "dias": [d.isoformat() for d in lista], "saida": saida.isoformat(), "volta": volta.isoformat(),
                            "operador": op["nome"]},
                    justificativa=justificativa, ip=ip,
                )
            presencas = len([d for d in dias if d not in ja_ferias])
            conn.commit()
        except Exception:
            conn.rollback()  # desfaz também o cabeçalho criado por _wfm_cabecalho(criar=True) (conexão sem autocommit)
            raise
        finally:
            conn.close()
        return {
            "success": True, "id_operador": id_operador, "operador": op["nome"], "operacao": operacao, "turno": codigo_ferias,
            "saida": saida.isoformat(), "volta": volta.isoformat(), "dias": len(dias), "dias_escala_criados": criados,
            "dias_escala_substituidos": substituidos, "presencas_ferias": presencas, "meses_publicados": publicados, "avisos": avisos,
            "observacao": ("A escala de " + ", ".join(publicados) + " já está publicada: as férias valem na versão publicada só depois de nova publicação.")
            if publicados else "",
        }

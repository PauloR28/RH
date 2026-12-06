"""WFM: "Registrar Turnover" — desligamento IRREVERSÍVEL do operador a partir da data X (V081, 06/dez/2026).

Reaproveita o status TO (TURNOVER, fora do cálculo). A ação: grava o evento (`usuarios_desligamento`), lança TO manual em X (o TO
herdado vale de X em diante) e desativa o perfil — na hora se X <= hoje; se X é futura, o evento fica pendente e a desativação é
aplicada em X pelo mecanismo lazy (`usuarios_desligamento.aplicar_vencidos`), sem scheduler. Sem segunda pessoa: a confirmação é o
nome do operador digitado, conferido AQUI (backend). Não existe fluxo de anulação: readmissão = novo cadastro.
"""

from __future__ import annotations

import logging
from datetime import date, timedelta
from typing import Any

from fastapi import HTTPException, status

from ..services import wfm_presenca_status, wfm_scope
from ..services.helpers import normalize_text
from .usuarios_desligamento import (
    desligamento_do_usuario,
    ensure_usuarios_desligamento_schema,
    nome_confere,
)

logger = logging.getLogger(__name__)

PERMISSAO_REGISTRAR = "wfm.turnover.registrar"
LIMITE_FUTURO_DIAS = 366  # trava de digitação (ano errado)
LIMITE_PASSADO_DIAS = 30  # decisão do Paulo (06/dez/2026): X no passado até 30 dias


def _http(code: int, msg: str) -> HTTPException:
    return HTTPException(status_code=code, detail=msg)


def _parse_data(valor: Any) -> date:
    try:
        return date.fromisoformat(str(valor))
    except ValueError:
        raise _http(status.HTTP_400_BAD_REQUEST, "Data inválida (AAAA-MM-DD).")


class WfmTurnoverRepositoryMixin:
    def wfm_registrar_turnover(
        self, user, operacao: str, id_operador: int, data: Any, confirmar_nome: str, motivo: str = "", *, ip: str = ""
    ) -> dict:
        """Escopo: Supervisor só da própria equipe, Gestor/Control Desk/Administrador dentro das operações permitidas; o operador
        nunca (a chave não é dele e `pode_editar_escala_de` recusa quem só vê a si mesmo). Ninguém desliga a si mesmo."""
        self._wfm_exigir_chave(user, PERMISSAO_REGISTRAR)
        if getattr(user, "id_usuario", None) is not None and int(id_operador) == int(user.id_usuario):
            raise _http(status.HTTP_403_FORBIDDEN, "Você não pode registrar o próprio Turnover.")  # antes de qualquer consulta
        x = _parse_data(data)
        hoje = date.today()
        if x < hoje - timedelta(days=LIMITE_PASSADO_DIAS):
            raise _http(status.HTTP_400_BAD_REQUEST, f"A data do desligamento não pode ser anterior a {LIMITE_PASSADO_DIAS} dias atrás.")
        if x > hoje + timedelta(days=LIMITE_FUTURO_DIAS):
            raise _http(status.HTTP_400_BAD_REQUEST, "Data do desligamento muito distante: confira o ano.")
        motivo = normalize_text(motivo)[:300] or None
        autor = normalize_text(getattr(user, "nome", "")) or getattr(user, "username", "") or "sistema"
        conn = self._connect()
        try:
            cursor = conn.cursor()
            ensure_usuarios_desligamento_schema(cursor)
            operacao = self._wfm_exigir_operacao(cursor, user, operacao, escrita=True)
            operador = self._wfm_operador_da_operacao(cursor, operacao, int(id_operador))
            self._wfm_exigir_edicao_do_operador(cursor, user, operacao, int(id_operador))
            if desligamento_do_usuario(cursor, int(id_operador)):
                raise _http(status.HTTP_409_CONFLICT, "Desligado por Turnover: o Turnover deste operador já foi registrado.")
            if not nome_confere(confirmar_nome, operador["nome"]):
                raise _http(status.HTTP_400_BAD_REQUEST, "A confirmação não confere com o nome do operador.")
            base = wfm_scope.operacao_base(operacao)

            try:
                cursor.execute(
                    "INSERT INTO dbo.usuarios_desligamento (id_usuario, operacao_base, data_desligamento, registrado_por, confirmado_por, motivo) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    # confirmado_por = quem confirmou (login do ator); o nome digitado do operador não é gravado (minimização).
                    (int(id_operador), base, x, autor, (getattr(user, "username", "") or autor)[:180], motivo),
                )
            except Exception as exc:  # noqa: BLE001 - corrida/clique duplo: UNIQUE(id_usuario)
                if "Integrity" in type(exc).__name__ or "UNIQUE" in str(exc).upper() or "2627" in str(exc) or "2601" in str(exc):
                    try:
                        conn.rollback()
                    except Exception:  # noqa: BLE001  # nosec B110 - rollback best-effort
                        pass
                    raise _http(status.HTTP_409_CONFLICT, "Turnover já registrado para este colaborador.")
                raise
            cursor.execute(
                "SELECT id_presenca, status, observacao FROM dbo.wfm_presencas WHERE operacao = ? AND id_operador = ? AND data = ?",
                (operacao, int(id_operador), x),
            )
            atual = cursor.fetchone()
            obs = ("Turnover registrado. " + (motivo or ""))[:300].strip()
            if atual:
                cursor.execute(
                    "UPDATE dbo.wfm_presencas SET status = ?, observacao = ?, lancado_por = ?, atualizado_em = GETDATE() WHERE id_presenca = ?",
                    (wfm_presenca_status.TURNOVER, obs, autor, int(atual[0])),
                )
            else:
                cursor.execute(
                    "INSERT INTO dbo.wfm_presencas (operacao, id_operador, data, status, observacao, lancado_por) VALUES (?, ?, ?, ?, ?, ?)",
                    (operacao, int(id_operador), x, wfm_presenca_status.TURNOVER, obs, autor),
                )
            depois = {
                "data_desligamento": x.isoformat(), "operador": operador["nome"], "confirmado_por": getattr(user, "username", "") or autor,
                "motivo": motivo, "perfil_desativado": "na hora" if x <= hoje else f"em {x.isoformat()} (agendado)",
            }
            self.wfm_audit(
                cursor, user, operacao=operacao, acao="registrar_turnover", entidade="turnover",
                entidade_id=f"{int(id_operador)}:{x.isoformat()}",
                antes={"status": normalize_text(atual[1]), "observacao": normalize_text(atual[2])} if atual else None,
                depois=depois, justificativa=motivo or "", ip=ip,
            )
            self._insert_audit_log(
                cursor, user=user, modulo="Usuários", acao="registrar_turnover", entidade="usuario", entidade_id=str(int(id_operador)),
                valor_novo=depois, justificativa=motivo or "", sucesso=True,
            )
            conn.commit()
        finally:
            conn.close()

        desativado = False
        if x <= hoje:
            desativado = self._wfm_aplicar_desativacao_turnover(user, int(id_operador), x)
        return {"success": True, "data": x.isoformat(), "desativado": desativado, "agendado": not desativado}

    def _wfm_aplicar_desativacao_turnover(self, user, id_operador: int, x: date) -> bool:
        """X <= hoje: desativa na hora (sessão encerrada) pelo caminho oficial. Se falhar, o evento fica pendente e o mecanismo
        lazy conclui (o acesso já cai pelo cache/login, que tratam X <= hoje como sem acesso)."""
        try:
            self.set_system_user_status(
                id_operador, {"acao": "desativar", "justificativa": f"Turnover em {x.isoformat()}"}, actor=user
            )
        except Exception:  # noqa: BLE001
            logger.exception("Turnover registrado, mas a desativação imediata falhou; o mecanismo lazy conclui.")
            return False
        conn = self._connect()
        try:
            cursor = conn.cursor()
            cursor.execute("UPDATE dbo.usuarios_desligamento SET aplicado_em = GETDATE() WHERE id_usuario = ? AND aplicado_em IS NULL", (id_operador,))
            conn.commit()
        finally:
            conn.close()
        return True

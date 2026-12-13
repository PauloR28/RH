"""WFM: cadastro dos status de presença personalizados da operação (V078).

Os status de sistema ficam no código (`services/wfm_presenca_status.py`) e não se alteram por aqui. Os personalizados são da
OPERAÇÃO-BASE (as escalas dela, `OP::ESCALA`, usam os mesmos), isolados por operação: quem não vê a operação não lista nem
altera os status dela. Já usado em `wfm_presencas` = só pode ser desativado (o histórico e as contas dele não mudam).
"""

from __future__ import annotations

from fastapi import HTTPException, status

from ..services import wfm_presenca_status as ps
from ..services import wfm_scope
from ..services.helpers import normalize_text
from .usuarios_desligamento import desligamentos_da_operacao
from .wfm_schema_v078 import ensure_wfm_v078

PERMISSAO_EDITAR = "wfm.presenca_status.editar"


def _http(code: int, msg: str) -> HTTPException:
    return HTTPException(status_code=code, detail=msg)


def chaves_da_operacao(operacao: str) -> tuple[str, str]:
    """(operação-base, padrão LIKE das escalas próprias dela, "OP::%"), com os curingas da chave escapados."""
    base = wfm_scope.operacao_base(operacao)
    return base, base.replace("[", "[[]").replace("_", "[_]").replace("%", "[%]") + wfm_scope.SEPARADOR_TIPO + "%"


def ler_presencas(cursor, operacao: str, ini, fim, ids) -> list[tuple]:
    """Presenças dos operadores `ids` no período, vistas de qualquer escala da MESMA operação-base: uma por pessoa e dia
    (precedência em `services.wfm_presenca_status.escolher_presencas`). `operacao` já deve ter o escopo validado.
    Devolve (id_operador, data, status, observacao, lancado_por, operacao, atualizado_em). Nada é gravado."""
    ids = [int(i) for i in ids]
    if not ids:
        return []
    base, escalas = chaves_da_operacao(operacao)
    cursor.execute(
        "SELECT id_operador, data, status, observacao, lancado_por, operacao, atualizado_em FROM dbo.wfm_presencas "  # nosec B608 - só marcadores "?"
        f"WHERE (operacao = ? OR operacao LIKE ?) AND data BETWEEN ? AND ? AND id_operador IN ({','.join('?' for _ in ids)})",
        (base, escalas, ini, fim, *ids),
    )
    return ps.escolher_presencas(cursor.fetchall(), operacao)


class WfmPresencaStatusRepositoryMixin:
    def _wfm_garantir_v078(self, cursor) -> None:
        """Se a V078 ainda não rodou neste ambiente, cria a tabela (idempotente) na primeira necessidade."""
        if getattr(type(self), "_wfm_v078_ok", False):
            return
        cursor.execute("SELECT OBJECT_ID('dbo.wfm_presenca_status', 'U')")
        if cursor.fetchone()[0] is None:
            ensure_wfm_v078(cursor)
            cursor.connection.commit()
        type(self)._wfm_v078_ok = True

    def _wfm_catalogo_personalizado(self, cursor, operacao: str) -> dict[str, dict]:
        """codigo -> {sigla, rotulo, categoria, ativo} dos status personalizados da operação-base (ativos E inativos: um
        inativo ainda está no histórico e precisa da categoria para as contas). Tabela ausente = nenhum."""
        base = wfm_scope.operacao_base(operacao)
        try:
            cursor.execute(
                "SELECT codigo, sigla, rotulo, categoria, ativo FROM dbo.wfm_presenca_status WHERE operacao = ?",
                (base,),
            )
            linhas = cursor.fetchall()
        except Exception:  # noqa: BLE001 - migration pendente: só os de sistema valem
            return {}
        return {
            normalize_text(r[0]).upper(): {"sigla": normalize_text(r[1]), "rotulo": normalize_text(r[2]),
                                            "categoria": normalize_text(r[3]).upper(), "ativo": bool(r[4])}
            for r in linhas
        }

    def _wfm_mapa_categorias(self, cursor, operacao: str) -> dict[str, str]:
        return {c: v["categoria"] for c, v in self._wfm_catalogo_personalizado(cursor, operacao).items()}

    def _wfm_turnover_herdado(self, cursor, operacao: str, ini, fim, ids=None) -> set:
        """(id_operador, dia) em TO herdado no período (TO vale daquele dia em diante na operação-base). Derivado na leitura:
        nada é gravado. Falha de leitura = nenhum herdado (não inventa desligamento). Sem subconsulta correlacionada:
          1) quem tem TO até `fim` (e o último TO antes de `ini`) — sem ninguém, para aqui (caso comum, uma consulta só);
          2) só para esses operadores, os lançamentos desde o mais antigo entre "último TO antes de `ini`" e `ini`."""
        base = wfm_scope.operacao_base(operacao)
        like = base.replace("[", "[[]").replace("_", "[_]").replace("%", "[%]") + wfm_scope.SEPARADOR_TIPO + "%"
        escopo = "(operacao = ? OR operacao LIKE ?)"
        ids = [int(i) for i in (ids or [])]
        try:
            filtro_ids = f" AND id_operador IN ({','.join('?' for _ in ids)})" if ids else ""
            cursor.execute(
                "SELECT id_operador, MAX(CASE WHEN data < ? THEN data END) FROM dbo.wfm_presencas "  # nosec B608 - só marcadores "?"
                f"WHERE {escopo} AND status = 'TURNOVER' AND data <= ?{filtro_ids} GROUP BY id_operador",
                (ini, base, like, fim, *ids),
            )
            com_to = {int(r[0]): r[1] for r in cursor.fetchall()}
            deslig = desligamentos_da_operacao(cursor, base, fim, ids)  # V081: irreversível, vale de X em diante
            for id_op, x in deslig.items():
                com_to.setdefault(id_op, x if x < ini else None)
            if not com_to:
                return set()
            desde = min([ini, *(d for d in com_to.values() if d is not None)])
            alvos = sorted(com_to)
            cursor.execute(
                "SELECT id_operador, data, status, lancado_por FROM dbo.wfm_presencas "  # nosec B608 - só marcadores "?"
                f"WHERE {escopo} AND data BETWEEN ? AND ? AND id_operador IN ({','.join('?' for _ in alvos)})",
                (base, like, desde, fim, *alvos),
            )
            linhas = [
                (int(r[0]), r[1], normalize_text(r[2]), normalize_text(r[3]) != ps.PRESENCA_AUTOMATICA)
                for r in cursor.fetchall()
            ]
        except Exception:  # noqa: BLE001 - WFM ausente no ambiente
            return set()
        return ps.dias_turnover_herdado(linhas, ini, fim, deslig)

    def _wfm_exigir_status_presenca(self, cursor, operacao: str, codigo: str) -> None:
        """Lançamento aceita os de sistema e os personalizados ATIVOS da operação (os de outra operação, não)."""
        if codigo in ps.CATEGORIA_SISTEMA:
            return
        item = self._wfm_catalogo_personalizado(cursor, operacao).get(codigo)
        if not item or not item["ativo"]:
            raise _http(status.HTTP_400_BAD_REQUEST, "Status de presença inválido.")

    @staticmethod
    def _wfm_status_em_uso(cursor, base: str, codigo: str) -> bool:
        cursor.execute(
            "SELECT TOP 1 1 FROM dbo.wfm_presencas WHERE status = ? AND (operacao = ? OR operacao LIKE ?)",
            (codigo, base, f"{base}{wfm_scope.SEPARADOR_TIPO}%"),
        )
        return cursor.fetchone() is not None

    def wfm_list_status_presenca(self, user, operacao: str) -> dict:
        conn = self._connect()
        try:
            cursor = conn.cursor()
            operacao = self._wfm_exigir_operacao(cursor, user, operacao)
            conn.commit()
            base = wfm_scope.operacao_base(operacao)
            personalizados = []
            try:
                cursor.execute(
                    "SELECT id_status, codigo, sigla, rotulo, categoria, ativo FROM dbo.wfm_presenca_status WHERE operacao = ? ORDER BY rotulo",
                    (base,),
                )
                linhas = cursor.fetchall()
            except Exception:  # noqa: BLE001 - migration pendente
                linhas = []
            for r in linhas:
                codigo = normalize_text(r[1]).upper()
                personalizados.append({
                    "id_status": int(r[0]), "codigo": codigo, "sigla": normalize_text(r[2]), "rotulo": normalize_text(r[3]),
                    "categoria": normalize_text(r[4]).upper(), "ativo": bool(r[5]), "sistema": False,
                    "em_uso": self._wfm_status_em_uso(cursor, base, codigo),
                })
            return {
                "operacao": base,
                "itens": ps.lista_sistema() + personalizados,
                "categorias": [{"chave": k, "rotulo": v} for k, v in ps.CATEGORIAS.items()],
                "pode_editar": bool(user.has_permission(PERMISSAO_EDITAR)),
            }
        finally:
            conn.close()

    def wfm_save_status_presenca(self, user, data: dict, id_status: int | None = None, *, ip: str = "") -> dict:
        self._wfm_exigir_chave(user, PERMISSAO_EDITAR)
        try:
            limpo = ps.validar_personalizado(data, novo=not id_status)
        except ValueError as exc:
            raise _http(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
        conn = self._connect()
        try:
            cursor = conn.cursor()
            operacao = self._wfm_exigir_operacao(cursor, user, data.get("operacao", ""), escrita=True)
            base = wfm_scope.operacao_base(operacao)
            self._wfm_garantir_v078(cursor)
            autor = normalize_text(user.nome) or user.username
            cursor.execute(
                "SELECT TOP 1 1 FROM dbo.wfm_presenca_status WHERE operacao = ? AND sigla = ? AND id_status <> ?",
                (base, limpo["sigla"], int(id_status or 0)),
            )
            if cursor.fetchone():
                raise _http(status.HTTP_409_CONFLICT, "Já existe um status com esta sigla nesta operação.")
            if id_status:
                cursor.execute(
                    "SELECT codigo, sigla, rotulo, categoria, ativo FROM dbo.wfm_presenca_status WHERE id_status = ? AND operacao = ?",
                    (int(id_status), base),
                )
                row = cursor.fetchone()
                if not row:
                    raise _http(status.HTTP_404_NOT_FOUND, "Status não encontrado nesta operação.")
                codigo = normalize_text(row[0]).upper()
                if codigo in ps.CATEGORIA_SISTEMA:
                    raise _http(status.HTTP_403_FORBIDDEN, "Status do sistema não pode ser alterado.")
                antes = {"sigla": normalize_text(row[1]), "rotulo": normalize_text(row[2]), "categoria": normalize_text(row[3]).upper(), "ativo": bool(row[4])}
                mudou_conteudo = (limpo["sigla"], limpo["rotulo"], limpo["categoria"]) != (antes["sigla"], antes["rotulo"], antes["categoria"])
                if mudou_conteudo and self._wfm_status_em_uso(cursor, base, codigo):
                    raise _http(status.HTTP_409_CONFLICT, "Este status já foi usado em lançamentos: ele só pode ser ativado ou desativado.")
                cursor.execute(
                    "UPDATE dbo.wfm_presenca_status SET sigla = ?, rotulo = ?, categoria = ?, ativo = ?, atualizado_em = GETDATE() WHERE id_status = ? AND operacao = ?",
                    (limpo["sigla"], limpo["rotulo"], limpo["categoria"], 1 if limpo["ativo"] else 0, int(id_status), base),
                )
                resolved = int(id_status)
                self.wfm_audit(cursor, user, operacao=base, acao="salvar_status_presenca", entidade="status_presenca", entidade_id=resolved,
                               antes=antes, depois={k: limpo[k] for k in ("sigla", "rotulo", "categoria", "ativo")}, ip=ip)
            else:
                codigo = limpo["codigo"]
                cursor.execute("SELECT TOP 1 1 FROM dbo.wfm_presenca_status WHERE operacao = ? AND codigo = ?", (base, codigo))
                if cursor.fetchone():
                    raise _http(status.HTTP_409_CONFLICT, "Já existe um status com este código nesta operação.")
                cursor.execute(
                    "INSERT INTO dbo.wfm_presenca_status (operacao, codigo, sigla, rotulo, categoria, ativo, criado_por) "
                    "OUTPUT INSERTED.id_status VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (base, codigo, limpo["sigla"], limpo["rotulo"], limpo["categoria"], 1 if limpo["ativo"] else 0, autor),
                )
                resolved = int(cursor.fetchone()[0])
                self.wfm_audit(cursor, user, operacao=base, acao="criar_status_presenca", entidade="status_presenca", entidade_id=resolved,
                               depois={"codigo": codigo, **{k: limpo[k] for k in ("sigla", "rotulo", "categoria", "ativo")}}, ip=ip)
            conn.commit()
            return {"success": True, "id_status": resolved, "codigo": codigo}
        finally:
            conn.close()

    def wfm_excluir_status_presenca(self, user, id_status: int, operacao: str, *, ip: str = "") -> dict:
        """Exclui só o que nunca foi lançado; com lançamento, recusa e orienta a desativar (o histórico fica intacto)."""
        self._wfm_exigir_chave(user, PERMISSAO_EDITAR)
        conn = self._connect()
        try:
            cursor = conn.cursor()
            operacao = self._wfm_exigir_operacao(cursor, user, operacao, escrita=True)
            base = wfm_scope.operacao_base(operacao)
            self._wfm_garantir_v078(cursor)
            cursor.execute(
                "SELECT codigo, sigla, rotulo, categoria FROM dbo.wfm_presenca_status WHERE id_status = ? AND operacao = ?",
                (int(id_status), base),
            )
            row = cursor.fetchone()
            if not row:
                raise _http(status.HTTP_404_NOT_FOUND, "Status não encontrado nesta operação.")
            codigo = normalize_text(row[0]).upper()
            if codigo in ps.CATEGORIA_SISTEMA:
                raise _http(status.HTTP_403_FORBIDDEN, "Status do sistema não pode ser excluído.")
            if self._wfm_status_em_uso(cursor, base, codigo):
                raise _http(status.HTTP_409_CONFLICT, "Este status já foi usado em lançamentos e não pode ser excluído: desative-o.")
            cursor.execute("DELETE FROM dbo.wfm_presenca_status WHERE id_status = ? AND operacao = ?", (int(id_status), base))
            self.wfm_audit(cursor, user, operacao=base, acao="excluir_status_presenca", entidade="status_presenca", entidade_id=int(id_status),
                           antes={"codigo": codigo, "sigla": normalize_text(row[1]), "rotulo": normalize_text(row[2]), "categoria": normalize_text(row[3])}, ip=ip)
            conn.commit()
            return {"success": True}
        finally:
            conn.close()

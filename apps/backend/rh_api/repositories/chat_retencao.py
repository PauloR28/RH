"""Chat interno, Etapa 7 (14/nov/2026): prazo de guarda das mensagens (LGPD). Schema em chat_schema_v077.py, regras em
services/chat_retencao.py.

  * Ver e mudar o prazo: só o Administrador (perfil Administrador E permissão chat.administrar). Toda mudança vai para a
    auditoria (no router). Encurtar o prazo pede confirmação na tela com o número de mensagens que vão sair (`previa`).
  * Rotina diária (scheduler, 04:00 de Brasília): em lotes, grava as mensagens vencidas num ZIP de `chat-arquivo` (texto e
    dados, sem arquivos), confere o ZIP e só então apaga do banco a mensagem, o histórico de edições, as curtidas e os
    anexos (linha e arquivo em disco). Uma resposta a uma mensagem apagada continua existindo, só perde a citação.
  * Cada execução deixa 1 linha em `chat_retencao_execucoes`, sem conteúdo.
"""

from __future__ import annotations

import logging
from datetime import datetime

from fastapi import HTTPException, status

from ..rbac import ACCESS_DENIED_MESSAGE, ROLE_ADMIN
from ..services import chat_anexos as anexos_svc
from ..services import chat_regras as r
from ..services import chat_retencao as ret
from ..services.helpers import normalize_text, rows_to_dicts

logger = logging.getLogger(__name__)


def _http(codigo: int, detalhe: str) -> HTTPException:
    return HTTPException(status_code=codigo, detail=detalhe)


def _utc(valor) -> str | None:
    if isinstance(valor, datetime):
        return valor.replace(tzinfo=None).isoformat(timespec="seconds") + "Z"
    return None


def _marcadores(ids: list) -> str:
    return ", ".join("?" for _ in ids)


class ChatRetencaoRepositoryMixin:
    # ------------------------------------------------------------------ quem pode
    def _chat_exigir_administrador(self, user) -> None:
        if normalize_text(getattr(user, "perfil", "")) != ROLE_ADMIN or not user.has_permission(r.PERMISSAO_ADMINISTRAR):
            raise _http(status.HTTP_403_FORBIDDEN, ACCESS_DENIED_MESSAGE)

    # ------------------------------------------------------------------ leitura
    @staticmethod
    def _chat_retencao_meses(cursor) -> tuple[int, str | None, datetime | None]:
        cursor.execute("SELECT retencao_meses, atualizado_por, atualizado_em FROM dbo.chat_config WHERE id = 1")
        linha = cursor.fetchone()
        if not linha:
            return ret.PADRAO_MESES, None, None
        return int(linha[0]), linha[1], linha[2]

    @staticmethod
    def _chat_contar_vencidas(cursor, corte: datetime) -> tuple[int, int]:
        cursor.execute(
            "SELECT COUNT(*), (SELECT COUNT(*) FROM dbo.chat_anexos a JOIN dbo.chat_mensagens m2 ON m2.id_mensagem = a.id_mensagem "
            "WHERE m2.criado_em < ?) FROM dbo.chat_mensagens WHERE criado_em < ?",
            (corte, corte),
        )
        linha = cursor.fetchone()
        return int(linha[0] or 0), int(linha[1] or 0)

    def chat_retencao_config(self, user, *, agora: datetime | None = None) -> dict:
        self._chat_exigir_administrador(user)
        agora = agora or datetime.utcnow()
        conn, cursor = self._chat_abrir()
        try:
            meses, por, em = self._chat_retencao_meses(cursor)
            cursor.execute(
                "SELECT TOP 5 executado_em, retencao_meses, corte, mensagens, anexos, situacao, detalhe "
                "FROM dbo.chat_retencao_execucoes ORDER BY id_execucao DESC"
            )
            execucoes = rows_to_dicts(cursor, cursor.fetchall())
            return {
                "retencao_meses": meses,
                "opcoes": list(ret.OPCOES_MESES),
                "padrao": ret.PADRAO_MESES,
                "atualizado_por": por,
                "atualizado_em": _utc(em),
                "corte": _utc(ret.corte(agora, meses)),
                "execucoes": [
                    {**e, "executado_em": _utc(e["executado_em"]), "corte": _utc(e["corte"])} for e in execucoes
                ],
            }
        finally:
            conn.close()

    def chat_retencao_previa(self, user, meses, *, agora: datetime | None = None) -> dict:
        """Quantas mensagens (e anexos) sairiam na próxima rotina se o prazo fosse `meses`."""
        self._chat_exigir_administrador(user)
        try:
            meses = ret.meses_validos(meses)
        except ret.PrazoInvalido as exc:
            raise _http(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
        agora = agora or datetime.utcnow()
        corte = ret.corte(agora, meses)
        conn, cursor = self._chat_abrir()
        try:
            atual, _, _ = self._chat_retencao_meses(cursor)
            mensagens, anexos = self._chat_contar_vencidas(cursor, corte)
            return {"retencao_meses": meses, "atual": atual, "corte": _utc(corte), "mensagens": mensagens, "anexos": anexos}
        finally:
            conn.close()

    # ------------------------------------------------------------------ mudar
    def chat_retencao_definir(self, user, meses, confirmar: bool = False, *, agora: datetime | None = None) -> dict:
        self._chat_exigir_administrador(user)
        try:
            meses = ret.meses_validos(meses)
        except ret.PrazoInvalido as exc:
            raise _http(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
        agora = agora or datetime.utcnow()
        conn, cursor = self._chat_abrir()
        try:
            anterior, _, _ = self._chat_retencao_meses(cursor)
            vencidas = 0
            if meses < anterior:
                vencidas, _ = self._chat_contar_vencidas(cursor, ret.corte(agora, meses))
                if vencidas and not confirmar:
                    raise _http(
                        status.HTTP_409_CONFLICT,
                        f"Com {meses} meses, {vencidas} mensagem(ns) serão apagadas na próxima rotina. Confirme para continuar.",
                    )
            cursor.execute(
                "UPDATE dbo.chat_config SET retencao_meses = ?, atualizado_por = ?, atualizado_em = SYSUTCDATETIME() WHERE id = 1; "
                "IF @@ROWCOUNT = 0 INSERT INTO dbo.chat_config (id, retencao_meses, atualizado_por) VALUES (1, ?, ?);",
                (meses, user.username[:180], meses, user.username[:180]),
            )
            conn.commit()
            return {"retencao_meses": meses, "anterior": anterior, "a_apagar": vencidas}
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    # ------------------------------------------------------------------ rotina diária
    def _chat_retencao_lote(self, cursor, corte: datetime) -> tuple[list[dict], list[dict], list[dict], list[dict]]:
        cursor.execute(
            f"SELECT TOP ({ret.LOTE}) m.id_mensagem, m.id_canal, c.unidade, c.nome AS canal_nome, c.tipo AS canal_tipo, "
            "m.autor_id, m.autor_login, m.autor_nome, m.autor_cargo, m.texto, m.responde_a, m.criado_em, m.editado_em, m.apagado_em "
            "FROM dbo.chat_mensagens m JOIN dbo.chat_canais c ON c.id_canal = m.id_canal "
            "WHERE m.criado_em < ? ORDER BY m.id_mensagem",
            (corte,),
        )
        mensagens = rows_to_dicts(cursor, cursor.fetchall())
        if not mensagens:
            return [], [], [], []
        ids = [int(m["id_mensagem"]) for m in mensagens]
        historico, curtidas, anexos = [], [], []
        for i in range(0, len(ids), 500):
            bloco = ids[i:i + 500]
            marc = _marcadores(bloco)
            cursor.execute(
                f"SELECT id_mensagem, texto_anterior, editado_por, editado_em FROM dbo.chat_mensagens_historico "
                f"WHERE id_mensagem IN ({marc}) ORDER BY id_historico", bloco)
            historico += rows_to_dicts(cursor, cursor.fetchall())
            cursor.execute(
                f"SELECT id_mensagem, usuario, id_usuario, ativo, primeira_leitura_em, curtido_em, descurtido_em FROM dbo.chat_curtidas "
                f"WHERE id_mensagem IN ({marc})", bloco)
            curtidas += rows_to_dicts(cursor, cursor.fetchall())
            cursor.execute(
                f"SELECT id_anexo, id_mensagem, nome_original, chave, mime, tamanho, sha256, situacao, criado_em FROM dbo.chat_anexos "
                f"WHERE id_mensagem IN ({marc})", bloco)
            anexos += rows_to_dicts(cursor, cursor.fetchall())
        return mensagens, historico, curtidas, anexos

    @staticmethod
    def _chat_retencao_apagar(cursor, ids: list[int]) -> None:
        for i in range(0, len(ids), 500):
            bloco = ids[i:i + 500]
            marc = _marcadores(bloco)
            # Resposta mais nova a uma mensagem vencida fica; só perde a citação.
            cursor.execute(f"UPDATE dbo.chat_mensagens SET responde_a = NULL WHERE responde_a IN ({marc})", bloco)
            cursor.execute(f"DELETE FROM dbo.chat_curtidas WHERE id_mensagem IN ({marc})", bloco)
            cursor.execute(f"DELETE FROM dbo.chat_mensagens_historico WHERE id_mensagem IN ({marc})", bloco)
            cursor.execute(f"DELETE FROM dbo.chat_anexos WHERE id_mensagem IN ({marc})", bloco)
            cursor.execute(f"DELETE FROM dbo.chat_mensagens WHERE id_mensagem IN ({marc})", bloco)

    def _chat_retencao_apagar_arquivos(self, chaves: list[str]) -> None:
        for chave in chaves:
            for provedor in (anexos_svc.armazenamento(self.settings), anexos_svc.quarentena(self.settings)):
                try:
                    provedor.delete(chave)
                except Exception:  # pragma: no cover - arquivo preso/apagado à mão: a linha já saiu, segue o lote
                    logger.warning("Chat: não foi possível apagar o arquivo do anexo %s.", chave, exc_info=True)

    def chat_executar_retencao(self, *, agora: datetime | None = None) -> dict:
        """Rotina diária. Idempotente: sem mensagens vencidas, só registra a execução com zero."""
        if not ret.habilitada():
            return {"executado": False, "motivo": "desabilitada (RH_CHAT_RETENCAO_ENABLED)"}
        agora = (agora or datetime.utcnow()).replace(microsecond=0)
        pasta = ret.pasta_arquivo(self.settings)
        conn, cursor = self._chat_abrir()
        meses, total_msg, total_anx, arquivos = ret.PADRAO_MESES, 0, 0, []
        corte = ret.corte(agora, meses)
        try:
            meses, _, _ = self._chat_retencao_meses(cursor)
            corte = ret.corte(agora, meses)
            while True:
                mensagens, historico, curtidas, anexos = self._chat_retencao_lote(cursor, corte)
                if not mensagens:
                    break
                registros = ret.montar_registros(mensagens, historico, curtidas, anexos)
                destino = ret.gravar_arquivo(pasta, registros, agora=agora, corte_em=corte, meses=meses, sequencia=len(arquivos))
                ids = [int(m["id_mensagem"]) for m in mensagens]
                try:
                    self._chat_retencao_apagar(cursor, ids)
                    conn.commit()
                except Exception:
                    conn.rollback()
                    destino.unlink(missing_ok=True)  # nada saiu do banco: o ZIP deste lote não vale
                    raise
                self._chat_retencao_apagar_arquivos([a["chave"] for a in anexos if a.get("chave")])
                arquivos.append(destino.name)
                total_msg += len(ids)
                total_anx += len(anexos)
                if len(mensagens) < ret.LOTE:
                    break
            removidos = ret.limpar_arquivos_antigos(pasta, agora)
            self._chat_retencao_registrar(cursor, meses, corte, total_msg, total_anx, arquivos, "ok", None)
            conn.commit()
            return {"executado": True, "retencao_meses": meses, "corte": _utc(corte), "mensagens": total_msg,
                    "anexos": total_anx, "arquivos": arquivos, "arquivos_antigos_removidos": removidos}
        except Exception as exc:
            try:
                conn.rollback()
                self._chat_retencao_registrar(cursor, meses, corte, total_msg, total_anx, arquivos, "falha", str(exc)[:400])
                conn.commit()
            except Exception:  # pragma: no cover - banco fora do ar: fica só o log
                logger.exception("Chat: falha ao registrar a execução da retenção.")
            raise
        finally:
            conn.close()

    @staticmethod
    def _chat_retencao_registrar(cursor, meses, corte, mensagens, anexos, arquivos, situacao, detalhe) -> None:
        cursor.execute(
            "INSERT INTO dbo.chat_retencao_execucoes (retencao_meses, corte, mensagens, anexos, arquivos, situacao, detalhe) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (meses, corte, mensagens, anexos, (", ".join(arquivos))[:1000] or None, situacao, detalhe),
        )

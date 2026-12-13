"""Moderação do Chat (V094, 13/dez/2026): aba "Conversas" em Tecnologia > Chat. Listar e exportar conversas dos canais,
editar e excluir mensagens e fechar/reabrir canais. Toda checagem é no servidor:

  * `chat.exportar` (listar + exportar) e `chat.moderar` (listar + editar + excluir + fechar);
  * só canais de Unidades no escopo da pessoa; fora do escopo = 404 (não revela que existe);
  * conversa direta (DM) NUNCA entra: é privada entre as duas pessoas (LGPD).
Editar guarda o texto anterior em `chat_mensagens_historico`; excluir só marca `apagado_em`/`apagado_por` (o texto fica no banco).
"""

from __future__ import annotations

from fastapi import status

from ..rbac import ACCESS_DENIED_MESSAGE
from ..services import chat_moderacao as mod
from ..services import chat_regras as r
from ..services.helpers import normalize_text, rows_to_dicts
from .chat import _http, _utc
from .chat_curtidas import _nome


class ChatModeracaoRepositoryMixin:
    def _chat_mod_exigir(self, user, *chaves: str) -> None:
        if not user.has_any_permission(*chaves):
            raise _http(status.HTTP_403_FORBIDDEN, ACCESS_DENIED_MESSAGE)

    def _chat_mod_where(self, cursor, user, filtro: dict) -> tuple[str, list, dict[str, str]]:
        unidades = self._chat_unidades(cursor, user)
        if not unidades:
            return "1 = 0", [], {}
        unidade = normalize_text(filtro.get("operacao"))
        if unidade:
            if unidade not in unidades:
                raise _http(status.HTTP_404_NOT_FOUND, "Operação não encontrada no seu escopo.")
            unidades = {unidade: unidades[unidade]}
        marcadores = ",".join("?" for _ in unidades)
        where = [f"c.tipo <> 'direta' AND c.unidade IN ({marcadores}) AND m.apagado_em IS NULL"]  # nosec B608 - só "?" gerados aqui
        params: list = list(unidades)
        if filtro.get("id_canal"):
            where.append("m.id_canal = ?")
            params.append(int(filtro["id_canal"]))
        try:
            ini, fim = mod.intervalo_utc(filtro.get("de"), filtro.get("ate"))
        except mod.FiltroInvalido as exc:
            raise _http(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
        if ini:
            where.append("m.criado_em >= ?")
            params.append(ini)
        if fim:
            where.append("m.criado_em < ?")
            params.append(fim)
        termo = mod.like(filtro.get("q"))
        if termo:
            where.append("(m.texto LIKE ? ESCAPE '\\' OR m.autor_nome LIKE ? ESCAPE '\\')")
            params += [termo, termo]
        return " AND ".join(where), params, unidades

    _SQL_CONVERSAS = (
        "SELECT m.id_mensagem, m.id_canal, m.autor_nome, m.texto, m.criado_em, m.editado_em, c.nome AS canal, c.unidade, "
        "c.fechado_em, (SELECT COUNT(*) FROM dbo.chat_curtidas k WHERE k.id_mensagem = m.id_mensagem AND k.ativo = 1) AS curtidas "
        "FROM dbo.chat_mensagens m JOIN dbo.chat_canais c ON c.id_canal = m.id_canal WHERE "
    )

    def chat_conversas(self, user, filtro: dict) -> dict:
        """Aba Conversas: página de mensagens (mais novas primeiro) + opções de filtro (operações e canais do escopo)."""
        self._chat_mod_exigir(user, r.PERMISSAO_EXPORTAR, r.PERMISSAO_MODERAR)
        pagina = max(int(filtro.get("pagina") or 1), 1)
        conn, cursor = self._chat_abrir()
        try:
            where, params, unidades = self._chat_mod_where(cursor, user, filtro)
            cursor.execute(f"SELECT COUNT(*) FROM dbo.chat_mensagens m JOIN dbo.chat_canais c ON c.id_canal = m.id_canal WHERE {where}", tuple(params))  # nosec B608 - where montado só com "?"
            total = int(cursor.fetchone()[0])
            cursor.execute(
                f"{self._SQL_CONVERSAS}{where} ORDER BY m.id_mensagem DESC OFFSET ? ROWS FETCH NEXT ? ROWS ONLY",  # nosec B608
                tuple(params) + ((pagina - 1) * mod.TAMANHO_LISTA, mod.TAMANHO_LISTA),
            )
            itens = [
                {
                    "id": int(x["id_mensagem"]), "id_canal": int(x["id_canal"]), "autor": normalize_text(x["autor_nome"]),
                    "texto": str(x["texto"] or ""), "criado_em": _utc(x["criado_em"]), "editada": x["editado_em"] is not None,
                    "canal": normalize_text(x["canal"]), "operacao": unidades.get(normalize_text(x["unidade"]), normalize_text(x["unidade"])),
                    "curtidas": int(x["curtidas"] or 0),
                }
                for x in rows_to_dicts(cursor, cursor.fetchall())
            ]
            todas = self._chat_mod_unidades_canais(cursor, user)
            return {"total": total, "pagina": pagina, "tamanho": mod.TAMANHO_LISTA, "itens": itens, **todas,
                    "pode_exportar": user.has_permission(r.PERMISSAO_EXPORTAR), "pode_moderar": user.has_permission(r.PERMISSAO_MODERAR)}
        finally:
            conn.close()

    def _chat_mod_unidades_canais(self, cursor, user) -> dict:
        unidades = self._chat_unidades(cursor, user)
        canais = []
        if unidades:
            marcadores = ",".join("?" for _ in unidades)
            cursor.execute(
                f"SELECT id_canal, unidade, nome, fechado_em FROM dbo.chat_canais WHERE tipo <> 'direta' AND unidade IN ({marcadores}) "  # nosec B608
                "ORDER BY unidade, nome", tuple(unidades),
            )
            canais = [
                {"id": int(c["id_canal"]), "unidade": normalize_text(c["unidade"]), "nome": normalize_text(c["nome"]), "fechado": c["fechado_em"] is not None}
                for c in rows_to_dicts(cursor, cursor.fetchall())
            ]
        return {"operacoes": [{"chave": k, "nome": v} for k, v in unidades.items()], "canais": canais}

    def chat_conversas_exportar(self, user, filtro: dict) -> list[dict]:
        """Todas as mensagens do filtro (até LIMITE_EXPORTACAO), cada uma com a lista de quem curtiu. Só `chat.exportar`."""
        self._chat_mod_exigir(user, r.PERMISSAO_EXPORTAR)
        conn, cursor = self._chat_abrir()
        try:
            where, params, unidades = self._chat_mod_where(cursor, user, filtro)
            cursor.execute(
                f"SELECT TOP ({mod.LIMITE_EXPORTACAO + 1}) m.id_mensagem, m.autor_nome, m.texto, m.criado_em, c.nome AS canal, c.unidade "  # nosec B608
                f"FROM dbo.chat_mensagens m JOIN dbo.chat_canais c ON c.id_canal = m.id_canal WHERE {where} ORDER BY m.id_mensagem",
                tuple(params),
            )
            linhas = rows_to_dicts(cursor, cursor.fetchall())
            if len(linhas) > mod.LIMITE_EXPORTACAO:
                raise _http(status.HTTP_422_UNPROCESSABLE_CONTENT, f"Mais de {mod.LIMITE_EXPORTACAO} mensagens no filtro. Reduza o período.")
            curtiram: dict[int, list[str]] = {}
            ids = [int(x["id_mensagem"]) for x in linhas]
            for i in range(0, len(ids), 1000):  # limite de parâmetros do SQL Server
                lote = ids[i:i + 1000]
                cursor.execute(
                    "SELECT k.id_mensagem, k.usuario, u.nome, u.sobrenome FROM dbo.chat_curtidas k "  # nosec B608
                    f"LEFT JOIN dbo.usuarios u ON u.login = k.usuario WHERE k.ativo = 1 AND k.id_mensagem IN ({','.join('?' for _ in lote)}) "
                    "ORDER BY k.curtido_em", tuple(lote),
                )
                for idm, login, nome, sobrenome in cursor.fetchall():
                    curtiram.setdefault(int(idm), []).append(_nome(nome, sobrenome, login))
            return [
                {"id": int(x["id_mensagem"]), "autor": normalize_text(x["autor_nome"]), "texto": str(x["texto"] or ""),
                 "criado_em": x["criado_em"], "curtiram": curtiram.get(int(x["id_mensagem"]), []),
                 "canal": normalize_text(x["canal"]), "operacao": unidades.get(normalize_text(x["unidade"]), normalize_text(x["unidade"]))}
                for x in linhas
            ]
        finally:
            conn.close()

    def _chat_mod_mensagem(self, cursor, user, id_mensagem: int) -> dict:
        """Mensagem de canal (nunca DM) de Unidade no escopo da pessoa; senão 404."""
        cursor.execute(
            "SELECT m.id_mensagem, m.id_canal, m.texto, m.apagado_em, c.unidade, c.tipo FROM dbo.chat_mensagens m "
            "JOIN dbo.chat_canais c ON c.id_canal = m.id_canal WHERE m.id_mensagem = ?", (int(id_mensagem),),
        )
        linhas = rows_to_dicts(cursor, cursor.fetchall())
        if not linhas or normalize_text(linhas[0]["tipo"]) == "direta" or normalize_text(linhas[0]["unidade"]) not in self._chat_unidades(cursor, user):
            raise _http(status.HTTP_404_NOT_FOUND, "Mensagem não encontrada.")
        if linhas[0]["apagado_em"] is not None:
            raise _http(status.HTTP_409_CONFLICT, "Esta mensagem já foi excluída.")
        return linhas[0]

    def _chat_mod_saida(self, cursor, user, id_mensagem: int) -> dict:
        cursor.execute(self._SQL_MENSAGEM + "WHERE m.id_mensagem = ?", (int(id_mensagem),))
        saida = self._chat_saida(rows_to_dicts(cursor, cursor.fetchall())[0])
        if hasattr(self, "_chat_com_curtidas"):
            self._chat_com_curtidas(cursor, user, [saida])
        return saida

    def chat_moderar_editar(self, user, id_mensagem: int, texto) -> tuple[str, dict]:
        """Edita qualquer mensagem (sem o prazo de 15 min do autor). Devolve (texto anterior, mensagem nova)."""
        self._chat_mod_exigir(user, r.PERMISSAO_MODERAR)
        try:
            limpo = r.normalizar_texto(texto)
        except r.TextoInvalido as exc:
            raise _http(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
        conn, cursor = self._chat_abrir()
        try:
            atual = self._chat_mod_mensagem(cursor, user, id_mensagem)
            anterior = str(atual["texto"] or "")
            if anterior != limpo:
                cursor.execute(
                    "INSERT INTO dbo.chat_mensagens_historico (id_mensagem, texto_anterior, editado_por) VALUES (?, ?, ?)",
                    (int(id_mensagem), anterior, user.username[:180]),
                )
                cursor.execute("UPDATE dbo.chat_mensagens SET texto = ?, editado_em = SYSUTCDATETIME() WHERE id_mensagem = ? AND apagado_em IS NULL",
                               (limpo, int(id_mensagem)))
                conn.commit()
            return anterior, self._chat_mod_saida(cursor, user, id_mensagem)
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def chat_moderar_excluir(self, user, id_mensagem: int) -> dict:
        self._chat_mod_exigir(user, r.PERMISSAO_MODERAR)
        conn, cursor = self._chat_abrir()
        try:
            self._chat_mod_mensagem(cursor, user, id_mensagem)
            cursor.execute("UPDATE dbo.chat_mensagens SET apagado_em = SYSUTCDATETIME(), apagado_por = ? WHERE id_mensagem = ? AND apagado_em IS NULL",
                           (user.username[:180], int(id_mensagem)))
            conn.commit()
            return self._chat_mod_saida(cursor, user, id_mensagem)
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def chat_moderar_fechar(self, user, id_canal: int, fechar: bool) -> dict:
        """Fecha (ninguém envia; todos leem) ou reabre um canal. Vale para o Geral também; conversa direta fica de fora."""
        self._chat_mod_exigir(user, r.PERMISSAO_MODERAR)
        conn, cursor = self._chat_abrir()
        try:
            canal = self._chat_canal_admin(cursor, user, id_canal)  # 404 fora do escopo ou DM
            if fechar:
                cursor.execute("UPDATE dbo.chat_canais SET fechado_em = COALESCE(fechado_em, SYSUTCDATETIME()), fechado_por = COALESCE(fechado_por, ?), "
                               "atualizado_em = SYSUTCDATETIME(), atualizado_por = ? WHERE id_canal = ?",
                               (user.username[:180], user.username[:180], int(canal["id_canal"])))
            else:
                cursor.execute("UPDATE dbo.chat_canais SET fechado_em = NULL, fechado_por = NULL, atualizado_em = SYSUTCDATETIME(), "
                               "atualizado_por = ? WHERE id_canal = ?", (user.username[:180], int(canal["id_canal"])))
            conn.commit()
            return self._chat_canal_saida(self._chat_canal_admin(cursor, user, id_canal), self._chat_nomes_perfis(cursor))
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

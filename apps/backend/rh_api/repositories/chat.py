"""Chat interno, Etapa 1 (13/nov/2026): canais por Unidade, mensagens e leitura. Regras em services/chat_regras.py e
schema em repositories/chat_schema.py (V072).

Toda checagem é no servidor: permissão `chat.usar`, escopo de Unidade (Administrador/Gestor = todas; os demais só as
vinculadas), função "chat" ligada na Unidade e quem pode enviar. Canal fora do escopo responde 404 (não revela que existe).
Datas em UTC no banco; saem em ISO com "Z" e a tela converte para a hora local.
"""

from __future__ import annotations

import threading
import time
from datetime import datetime
from typing import Any

from fastapi import HTTPException, status

from ..rbac import ACCESS_DENIED_MESSAGE
from ..services import chat_regras as r
from ..services.helpers import normalize_text, rows_to_dicts
from .chat_schema import SQL_SEMEAR_GERAL, ensure_chat_schema

_SEMEAR_A_CADA_SEGUNDOS = 60.0
_semear_lock = threading.Lock()
_semeado_em = 0.0


def _nome(user) -> str:
    return (" ".join(p for p in (normalize_text(getattr(user, "nome", "")), normalize_text(getattr(user, "sobrenome", ""))) if p)
            or normalize_text(getattr(user, "username", "")))


def _cargo(user) -> str:
    return normalize_text(getattr(user, "cargo", "")) or normalize_text(getattr(user, "perfil_nome", ""))


def _utc(valor: Any) -> str | None:
    if isinstance(valor, datetime):
        return valor.replace(tzinfo=None).isoformat(timespec="seconds") + "Z"
    return None


def _http(codigo: int, detalhe: str) -> HTTPException:
    return HTTPException(status_code=codigo, detail=detalhe)


class ChatRepositoryMixin:
    # ------------------------------------------------------------------ infraestrutura
    def _chat_garantir_schema(self, cursor) -> None:
        """Se a V072 ainda não rodou neste ambiente (servidor ligado antes do deploy), aplica na primeira necessidade."""
        if getattr(type(self), "_chat_v072_ok", False):
            return
        cursor.execute("SELECT OBJECT_ID('dbo.chat_canais', 'U'), OBJECT_ID('dbo.chat_mensagens', 'U'), OBJECT_ID('dbo.chat_leitura', 'U')")
        if any(v is None for v in cursor.fetchone()):
            ensure_chat_schema(cursor)
            cursor.connection.commit()
        type(self)._chat_v072_ok = True

    def _chat_abrir(self):
        conn = self._connect()
        cursor = conn.cursor()
        self._chat_garantir_schema(cursor)
        return conn, cursor

    @staticmethod
    def _chat_semear_geral(cursor) -> None:
        """Unidade criada depois da V072 também ganha o seu "Geral" (no máximo uma vez por minuto)."""
        global _semeado_em
        agora = time.monotonic()
        if agora - _semeado_em < _SEMEAR_A_CADA_SEGUNDOS:
            return
        with _semear_lock:
            if agora - _semeado_em < _SEMEAR_A_CADA_SEGUNDOS:
                return
            cursor.execute(SQL_SEMEAR_GERAL)
            cursor.connection.commit()
            _semeado_em = agora

    # ------------------------------------------------------------------ escopo
    def _chat_exigir_permissao(self, user) -> None:
        if not user.has_permission(r.PERMISSAO_USAR):
            raise _http(status.HTTP_403_FORBIDDEN, ACCESS_DENIED_MESSAGE)

    def _chat_unidades(self, cursor, user) -> dict[str, str]:
        """{chave: nome} das Unidades ativas no escopo da pessoa (antes da camada função)."""
        cursor.execute("SELECT chave, nome FROM dbo.operacoes WHERE ativo = 1 AND chave IS NOT NULL ORDER BY nome")
        ativas = {normalize_text(c): normalize_text(n) or normalize_text(c) for c, n in cursor.fetchall() if normalize_text(c)}
        vinculos: list[str] = []
        if not r.escopo_global(user.perfil) and getattr(user, "id_usuario", None):
            cursor.execute("SELECT operacao FROM dbo.usuarios_operacoes WHERE id_usuario = ?", (int(user.id_usuario),))
            vinculos = [normalize_text(row[0]) for row in cursor.fetchall()]
        return {u: ativas[u] for u in r.unidades_visiveis(user.perfil, vinculos, ativas)}

    @staticmethod
    def _chat_funcao_ligada(unidade: str) -> bool:
        from ..services import acesso, acesso_cache

        try:
            return acesso.funcao_ligada_na_unidade(r.FUNCAO_CHAT, unidade, acesso_cache.modulo_da_unidade(unidade))
        except Exception:  # noqa: BLE001 - estado de módulos ilegível: a camada de módulos já "falha aberta" com os padrões
            return True

    def _chat_canais_visiveis(self, cursor, user) -> list[dict]:
        unidades = self._chat_unidades(cursor, user)
        unidades = {u: n for u, n in unidades.items() if self._chat_funcao_ligada(u)}
        if not unidades:
            return []
        self._chat_semear_geral(cursor)
        marcadores = ",".join("?" for _ in unidades)
        cursor.execute(
            f"SELECT id_canal, unidade, nome, tipo, quem_envia, ativo FROM dbo.chat_canais WHERE ativo = 1 AND unidade IN ({marcadores}) "
            "ORDER BY unidade, CASE WHEN nome = N'Geral' THEN 0 ELSE 1 END, nome",
            tuple(unidades),
        )
        canais = rows_to_dicts(cursor, cursor.fetchall())
        for c in canais:
            c["unidade"] = normalize_text(c["unidade"])
            c["unidade_nome"] = unidades.get(c["unidade"], c["unidade"])
        ordem = list(unidades)
        canais.sort(key=lambda c: (ordem.index(c["unidade"]) if c["unidade"] in ordem else 999, 0 if c["nome"] == r.CANAL_PADRAO else 1, c["nome"]))
        return canais

    def _chat_canal(self, cursor, user, id_canal: int) -> dict:
        self._chat_exigir_permissao(user)
        for canal in self._chat_canais_visiveis(cursor, user):
            if int(canal["id_canal"]) == int(id_canal):
                return canal
        raise _http(status.HTTP_404_NOT_FOUND, "Canal não encontrado.")

    def chat_ids_canais(self, user) -> list[int]:
        """Canais que a conexão em tempo real desta pessoa pode receber (recalculado periodicamente pelo /chat/ws)."""
        if not user.has_permission(r.PERMISSAO_USAR):
            return []
        conn, cursor = self._chat_abrir()
        try:
            return [int(c["id_canal"]) for c in self._chat_canais_visiveis(cursor, user)]
        finally:
            conn.close()

    # ------------------------------------------------------------------ canais
    def chat_listar_canais(self, user) -> dict:
        self._chat_exigir_permissao(user)
        conn, cursor = self._chat_abrir()
        try:
            canais = self._chat_canais_visiveis(cursor, user)
            nao_lidas: dict[int, int] = {}
            pessoas: dict[str, int] = {}
            if canais:
                ids = [int(c["id_canal"]) for c in canais]
                marcadores = ",".join("?" for _ in ids)
                cursor.execute(
                    "SELECT m.id_canal, COUNT(*) FROM dbo.chat_mensagens m "
                    "LEFT JOIN dbo.chat_leitura l ON l.id_canal = m.id_canal AND l.usuario = ? "
                    f"WHERE m.id_canal IN ({marcadores}) AND m.id_mensagem > ISNULL(l.ultima_mensagem_lida, 0) "
                    "AND m.apagado_em IS NULL AND m.autor_login <> ? GROUP BY m.id_canal",
                    (user.username, *ids, user.username),
                )
                nao_lidas = {int(c): int(n) for c, n in cursor.fetchall()}
                unidades = sorted({c["unidade"] for c in canais})
                marcadores = ",".join("?" for _ in unidades)
                cursor.execute(
                    "SELECT uo.operacao, COUNT(DISTINCT uo.id_usuario) FROM dbo.usuarios_operacoes uo "
                    "JOIN dbo.usuarios u ON u.id_usuario = uo.id_usuario "
                    f"WHERE uo.operacao IN ({marcadores}) AND u.status = 'Ativo' GROUP BY uo.operacao",
                    tuple(unidades),
                )
                pessoas = {normalize_text(u): int(n) for u, n in cursor.fetchall()}
            return {
                "eu": {"login": user.username, "nome": _nome(user), "cargo": _cargo(user), "iniciais": r.iniciais(_nome(user))},
                "canais": [
                    {
                        "id": int(c["id_canal"]),
                        "nome": normalize_text(c["nome"]),
                        "unidade": c["unidade"],
                        "unidade_nome": c["unidade_nome"],
                        "tipo": normalize_text(c["tipo"]) or "conversa",
                        "pode_enviar": r.pode_enviar(user.perfil, c),
                        "todos_enviam": r.perfis_que_enviam(c.get("quem_envia")) is None,
                        "nao_lidas": nao_lidas.get(int(c["id_canal"]), 0),
                        "pessoas": pessoas.get(c["unidade"], 0),
                    }
                    for c in canais
                ],
            }
        finally:
            conn.close()

    # ------------------------------------------------------------------ mensagens
    _SQL_MENSAGEM = (
        "SELECT m.id_mensagem, m.id_canal, m.autor_login, m.autor_nome, m.autor_cargo, m.texto, m.responde_a, "
        "m.criado_em, m.editado_em, m.apagado_em, r.autor_nome AS cita_autor, r.texto AS cita_texto, r.apagado_em AS cita_apagada "
        "FROM dbo.chat_mensagens m LEFT JOIN dbo.chat_mensagens r ON r.id_mensagem = m.responde_a "
    )

    @staticmethod
    def _chat_saida(linha: dict) -> dict:
        apagada = linha.get("apagado_em") is not None
        cita = None
        if linha.get("responde_a"):
            cita = {
                "id": int(linha["responde_a"]),
                "autor": normalize_text(linha.get("cita_autor")),
                "trecho": "" if linha.get("cita_apagada") is not None else r.citacao(linha.get("cita_texto")),
                "apagada": linha.get("cita_apagada") is not None,
            }
        nome = normalize_text(linha.get("autor_nome"))
        return {
            "id": int(linha["id_mensagem"]),
            "id_canal": int(linha["id_canal"]),
            "autor_login": normalize_text(linha.get("autor_login")),
            "autor_nome": nome,
            "autor_cargo": normalize_text(linha.get("autor_cargo")),
            "autor_iniciais": r.iniciais(nome),
            "texto": "" if apagada else str(linha.get("texto") or ""),
            "apagada": apagada,
            "editada": linha.get("editado_em") is not None,
            "criado_em": _utc(linha.get("criado_em")),
            "responde_a": cita,
        }

    def chat_mensagens(self, user, id_canal: int, antes_de: int | None = None, limite: int | None = None) -> dict:
        tamanho = r.limite_pagina(limite if limite is not None else r.TAMANHO_PAGINA)
        conn, cursor = self._chat_abrir()
        try:
            canal = self._chat_canal(cursor, user, id_canal)
            filtro, params = "", [int(canal["id_canal"])]
            if antes_de:
                filtro = " AND m.id_mensagem < ?"
                params.append(int(antes_de))
            cursor.execute(
                f"SELECT TOP ({tamanho + 1}) " + self._SQL_MENSAGEM[len("SELECT "):] +
                f"WHERE m.id_canal = ?{filtro} ORDER BY m.id_mensagem DESC",
                tuple(params),
            )
            linhas = rows_to_dicts(cursor, cursor.fetchall())
            tem_mais = len(linhas) > tamanho
            linhas = list(reversed(linhas[:tamanho]))
            return {"id_canal": int(canal["id_canal"]), "mensagens": [self._chat_saida(x) for x in linhas], "tem_mais": tem_mais}
        finally:
            conn.close()

    def chat_enviar(self, user, id_canal: int, texto: Any, responde_a: int | None = None) -> dict:
        try:
            limpo = r.normalizar_texto(texto)
        except r.TextoInvalido as exc:
            raise _http(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
        conn, cursor = self._chat_abrir()
        try:
            canal = self._chat_canal(cursor, user, id_canal)
            if not r.pode_enviar(user.perfil, canal):
                raise _http(status.HTTP_403_FORBIDDEN, "Neste canal só alguns perfis podem escrever.")
            if responde_a:
                cursor.execute(
                    "SELECT 1 FROM dbo.chat_mensagens WHERE id_mensagem = ? AND id_canal = ?", (int(responde_a), int(canal["id_canal"]))
                )
                if not cursor.fetchone():
                    raise _http(status.HTTP_422_UNPROCESSABLE_CONTENT, "A mensagem respondida não é deste canal.")
            cursor.execute(
                "INSERT INTO dbo.chat_mensagens (id_canal, autor_id, autor_login, autor_nome, autor_cargo, texto, responde_a) "
                "OUTPUT INSERTED.id_mensagem VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    int(canal["id_canal"]),
                    int(user.id_usuario) if getattr(user, "id_usuario", None) else None,
                    user.username[:180],
                    _nome(user)[:180],
                    (_cargo(user) or None) and _cargo(user)[:120],
                    limpo,
                    int(responde_a) if responde_a else None,
                ),
            )
            novo_id = int(cursor.fetchone()[0])
            self._chat_gravar_leitura(cursor, user.username, int(canal["id_canal"]), novo_id)
            conn.commit()
            cursor.execute(self._SQL_MENSAGEM + "WHERE m.id_mensagem = ?", (novo_id,))
            return self._chat_saida(rows_to_dicts(cursor, cursor.fetchall())[0])
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    # ------------------------------------------------------------------ leitura
    @staticmethod
    def _chat_gravar_leitura(cursor, usuario: str, id_canal: int, ate_id: int) -> None:
        """Avança a última lida (nunca volta). Upsert com trava para dois envios simultâneos da mesma pessoa."""
        cursor.execute(
            "UPDATE dbo.chat_leitura WITH (UPDLOCK, HOLDLOCK) SET ultima_mensagem_lida = ?, atualizado_em = SYSUTCDATETIME() "
            "WHERE usuario = ? AND id_canal = ? AND ultima_mensagem_lida < ?; "
            "IF @@ROWCOUNT = 0 AND NOT EXISTS (SELECT 1 FROM dbo.chat_leitura WHERE usuario = ? AND id_canal = ?) "
            "INSERT INTO dbo.chat_leitura (usuario, id_canal, ultima_mensagem_lida) VALUES (?, ?, ?);",
            (int(ate_id), usuario[:180], int(id_canal), int(ate_id), usuario[:180], int(id_canal), usuario[:180], int(id_canal), int(ate_id)),
        )

    def chat_marcar_lido(self, user, id_canal: int, ate_id: int | None = None) -> dict:
        conn, cursor = self._chat_abrir()
        try:
            canal = self._chat_canal(cursor, user, id_canal)
            cursor.execute("SELECT MAX(id_mensagem) FROM dbo.chat_mensagens WHERE id_canal = ?", (int(canal["id_canal"]),))
            maximo = int(cursor.fetchone()[0] or 0)
            alvo = maximo if not ate_id else min(int(ate_id), maximo)
            if alvo > 0:
                self._chat_gravar_leitura(cursor, user.username, int(canal["id_canal"]), alvo)
                conn.commit()
            return {"id_canal": int(canal["id_canal"]), "ultima_mensagem_lida": alvo}
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

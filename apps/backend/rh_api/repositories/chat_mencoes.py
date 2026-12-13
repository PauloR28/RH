"""Chat: marcar pessoas com @ (V096). Só marca quem VÊ o canal; o texto continua com "@Nome" e a tabela guarda quem foi marcado."""

from __future__ import annotations

from fastapi import status

from ..services import chat_regras as r
from ..services.helpers import normalize_text
from .chat_curtidas import _nome

MAX_MENCOES = 10


def _http(codigo: int, detalhe: str):
    from .chat import _http as http

    return http(codigo, detalhe)


class ChatMencoesRepositoryMixin:
    def _chat_quem_pode_ser_marcado(self, cursor, canal: dict) -> list[dict]:
        """Pessoas ativas da operação que hoje veem o canal (o canal já traz as pessoas/equipes escolhidas)."""
        roster = self._chat_roster(cursor, [canal["unidade"]]).get(canal["unidade"], [])
        return [p for p in roster if r.ve_o_canal(p["perfil"], canal, r.Quem(p["id"], p["equipe"]))]

    def chat_pessoas_marcaveis(self, user, id_canal: int, operacao: str | None = None) -> dict:
        """Lista para o "@": quem vê o canal (menos a própria pessoa), com nome e cargo."""
        conn, cursor = self._chat_abrir()
        try:
            canal = self._chat_canal(cursor, user, id_canal, operacao)
            if canal.get("tipo") == "direta":
                return {"id_canal": int(canal["id_canal"]), "pessoas": []}
            eu = int(getattr(user, "id_usuario", 0) or 0)
            pessoas = [p for p in self._chat_quem_pode_ser_marcado(cursor, canal) if p["id"] != eu]
            avatares = self._chat_avatares_por_id(cursor, [p["id"] for p in pessoas])
            return {
                "id_canal": int(canal["id_canal"]),
                "pessoas": [{"id": p["id"], "nome": p["nome"], "cargo": p["cargo"], "avatar": avatares.get(p["id"], "")} for p in pessoas],
            }
        finally:
            conn.close()

    def _chat_validar_mencoes(self, cursor, user, canal: dict, ids) -> list[int]:
        """Só marca quem vê o canal; repetidas e a própria pessoa são ignoradas; no máximo MAX_MENCOES."""
        eu = int(getattr(user, "id_usuario", 0) or 0)
        limpos: list[int] = []
        for i in ids or []:
            try:
                n = int(i)
            except (TypeError, ValueError):
                continue
            if n != eu and n not in limpos:
                limpos.append(n)
        if not limpos or canal.get("tipo") == "direta":
            return []
        if len(limpos) > MAX_MENCOES:
            raise _http(status.HTTP_422_UNPROCESSABLE_CONTENT, f"Marque no máximo {MAX_MENCOES} pessoas por mensagem.")
        validos = {p["id"] for p in self._chat_quem_pode_ser_marcado(cursor, canal)}
        if not set(limpos) <= validos:
            raise _http(status.HTTP_422_UNPROCESSABLE_CONTENT, "Só dá para marcar quem vê este canal.")
        return limpos

    @staticmethod
    def _chat_gravar_mencoes(cursor, id_mensagem: int, ids: list[int]) -> None:
        for i in ids:
            cursor.execute("INSERT INTO dbo.chat_mensagem_mencoes (id_mensagem, id_usuario) VALUES (?, ?)", (int(id_mensagem), int(i)))

    @staticmethod
    def _chat_anexar_mencoes(cursor, mensagens: list[dict]) -> None:
        """Acrescenta `mencoes` = [{id, nome}] a cada mensagem (a tela vê se EU estou na lista)."""
        for m in mensagens:
            m["mencoes"] = []
        ids = [m["id"] for m in mensagens if not m.get("apagada")]
        if not ids:
            return
        cursor.execute(
            "SELECT mm.id_mensagem, u.id_usuario, u.nome, u.sobrenome, u.login FROM dbo.chat_mensagem_mencoes mm "  # nosec B608
            f"JOIN dbo.usuarios u ON u.id_usuario = mm.id_usuario WHERE mm.id_mensagem IN ({','.join('?' for _ in ids)}) ORDER BY u.nome",
            tuple(ids),
        )
        por_mensagem: dict[int, list[dict]] = {}
        for id_msg, id_usuario, nome, sobrenome, login in cursor.fetchall():
            por_mensagem.setdefault(int(id_msg), []).append({"id": int(id_usuario), "nome": _nome(nome, sobrenome, login)})
        for m in mensagens:
            m["mencoes"] = por_mensagem.get(m["id"], [])

    @staticmethod
    def _chat_mencoes_nao_lidas(cursor, user, ids_canais: list[int]) -> dict[int, int]:
        """Marcações para MIM ainda não lidas, por canal (mesma régua do contador de não lidas)."""
        eu = int(getattr(user, "id_usuario", 0) or 0)
        if not eu or not ids_canais:
            return {}
        cursor.execute(
            "SELECT m.id_canal, COUNT(*) FROM dbo.chat_mensagem_mencoes mm "  # nosec B608
            "JOIN dbo.chat_mensagens m ON m.id_mensagem = mm.id_mensagem "
            "LEFT JOIN dbo.chat_leitura l ON l.id_canal = m.id_canal AND l.usuario = ? "
            f"WHERE mm.id_usuario = ? AND m.id_canal IN ({','.join('?' for _ in ids_canais)}) "
            "AND m.id_mensagem > ISNULL(l.ultima_mensagem_lida, 0) AND m.apagado_em IS NULL GROUP BY m.id_canal",
            (user.username, eu, *ids_canais),
        )
        return {int(c): int(n) for c, n in cursor.fetchall()}


__all__ = ["ChatMencoesRepositoryMixin", "MAX_MENCOES", "normalize_text"]

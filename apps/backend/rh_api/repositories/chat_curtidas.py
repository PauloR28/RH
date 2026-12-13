"""Chat interno, Etapa 5 (13/nov/2026): curtir = "li" e relatório de leitura. Schema em chat_schema_v076.py.

  * Curtir é a confirmação de leitura: quem e quando (UTC). Vale em qualquer canal que a pessoa vê, inclusive os em que ela só
    lê (é justamente o caso dos Comunicados) e na conversa direta. A própria mensagem não se curte.
  * Descurtir é permitido; a primeira confirmação (`primeira_leitura_em`) fica guardada e continua contando como "leu" no
    relatório. A curtida vigente (`ativo`) é a que aparece no número e a que tira o "pendente".
  * Comunicados: mensagem dos outros sem curtida vigente minha = pendente (contador por canal em /chat/canais).
  * Relatório por mensagem (quem leu, quando; quem ainda não leu entre os que veem o canal): só o autor e quem tem
    chat.administrar; conversa direta não tem relatório. Download registrado na auditoria (rota).
"""

from __future__ import annotations

from datetime import datetime

from fastapi import HTTPException, status

from ..rbac import ACCESS_DENIED_MESSAGE
from ..services import chat_regras as r
from ..services.helpers import normalize_text


def _http(codigo: int, detalhe: str) -> HTTPException:
    return HTTPException(status_code=codigo, detail=detalhe)


def _utc(valor) -> str | None:
    return valor.replace(tzinfo=None).isoformat(timespec="seconds") + "Z" if isinstance(valor, datetime) else None


def _nome(nome, sobrenome, login) -> str:
    return " ".join(p for p in (normalize_text(nome), normalize_text(sobrenome)) if p) or normalize_text(login)


class ChatCurtidasRepositoryMixin:
    # ------------------------------------------------------------------ contagens
    @staticmethod
    def _chat_curtidas_de(cursor, ids: list[int], usuario: str) -> dict[int, tuple[int, bool]]:
        if not ids:
            return {}
        marcadores = ",".join("?" for _ in ids)
        cursor.execute(
            "SELECT id_mensagem, SUM(CASE WHEN ativo = 1 THEN 1 ELSE 0 END), MAX(CASE WHEN usuario = ? AND ativo = 1 THEN 1 ELSE 0 END) "
            f"FROM dbo.chat_curtidas WHERE id_mensagem IN ({marcadores}) GROUP BY id_mensagem",
            (usuario, *ids),
        )
        return {int(i): (int(t or 0), bool(eu)) for i, t, eu in cursor.fetchall()}

    def _chat_com_curtidas(self, cursor, user, mensagens: list[dict]) -> list[dict]:
        """Acrescenta `curtidas` (total vigente) e `curti` (eu curti) a cada mensagem."""
        mapa = self._chat_curtidas_de(cursor, [m["id"] for m in mensagens], user.username)
        for m in mensagens:
            total, eu = mapa.get(m["id"], (0, False))
            m["curtidas"], m["curti"] = total, eu
        return mensagens

    @staticmethod
    def _chat_pendentes(cursor, usuario: str, ids_comunicados: list[int]) -> dict[int, int]:
        """Comunicados: mensagens dos outros (não apagadas) que eu ainda não curti, por canal."""
        if not ids_comunicados:
            return {}
        marcadores = ",".join("?" for _ in ids_comunicados)
        cursor.execute(
            "SELECT m.id_canal, COUNT(*) FROM dbo.chat_mensagens m "
            f"WHERE m.id_canal IN ({marcadores}) AND m.apagado_em IS NULL AND m.autor_login <> ? "
            "AND NOT EXISTS (SELECT 1 FROM dbo.chat_curtidas c WHERE c.id_mensagem = m.id_mensagem AND c.usuario = ? AND c.ativo = 1) "
            "GROUP BY m.id_canal",
            (*ids_comunicados, usuario, usuario),
        )
        return {int(c): int(n) for c, n in cursor.fetchall()}

    # ------------------------------------------------------------------ curtir / descurtir
    def chat_curtir(self, user, id_mensagem: int, curtir: bool = True, operacao: str | None = None) -> dict:
        conn, cursor = self._chat_abrir()
        try:
            cursor.execute("SELECT id_canal, autor_login, apagado_em FROM dbo.chat_mensagens WHERE id_mensagem = ?", (int(id_mensagem),))
            linha = cursor.fetchone()
            if not linha:
                raise _http(status.HTTP_404_NOT_FOUND, "Mensagem não encontrada.")
            id_canal, autor, apagada = linha
            canal = self._chat_canal(cursor, user, int(id_canal), operacao)  # não vê o canal/DM (ou é de outra operação): 404
            if normalize_text(autor) == user.username:
                raise _http(status.HTTP_422_UNPROCESSABLE_CONTENT, "A própria mensagem não se curte: o número mostra quem leu.")
            if apagada is not None:
                raise _http(status.HTTP_409_CONFLICT, "Esta mensagem foi apagada.")
            if curtir:
                cursor.execute(
                    "UPDATE dbo.chat_curtidas SET ativo = 1, curtido_em = SYSUTCDATETIME(), descurtido_em = NULL "
                    "WHERE id_mensagem = ? AND usuario = ? AND ativo = 0; "
                    "IF NOT EXISTS (SELECT 1 FROM dbo.chat_curtidas WHERE id_mensagem = ? AND usuario = ?) "
                    "INSERT INTO dbo.chat_curtidas (id_mensagem, usuario, id_usuario) VALUES (?, ?, ?);",
                    (int(id_mensagem), user.username, int(id_mensagem), user.username, int(id_mensagem), user.username[:180],
                     int(user.id_usuario) if getattr(user, "id_usuario", None) else None),
                )
            else:
                cursor.execute(
                    "UPDATE dbo.chat_curtidas SET ativo = 0, descurtido_em = SYSUTCDATETIME() WHERE id_mensagem = ? AND usuario = ? AND ativo = 1",
                    (int(id_mensagem), user.username),
                )
            conn.commit()
            total, eu = self._chat_curtidas_de(cursor, [int(id_mensagem)], user.username).get(int(id_mensagem), (0, False))
            return {"id_mensagem": int(id_mensagem), "id_canal": int(canal["id_canal"]), "curtidas": total, "curti": eu}
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    # ------------------------------------------------------------------ relatório de leitura
    def chat_relatorio_leitura(self, user, id_mensagem: int, operacao: str | None = None) -> dict:
        """Quem leu (curtiu ao menos uma vez) e quem ainda não leu, entre as pessoas que veem o canal. Só autor ou admin."""
        conn, cursor = self._chat_abrir()
        try:
            cursor.execute(
                "SELECT id_canal, autor_login, autor_nome, texto, criado_em, apagado_em FROM dbo.chat_mensagens WHERE id_mensagem = ?",
                (int(id_mensagem),),
            )
            linha = cursor.fetchone()
            if not linha:
                raise _http(status.HTTP_404_NOT_FOUND, "Mensagem não encontrada.")
            id_canal, autor, autor_nome, texto, criado_em, apagada = linha
            if normalize_text(autor) == user.username:
                canal = self._chat_canal(cursor, user, int(id_canal), operacao)
            elif user.has_permission(r.PERMISSAO_ADMINISTRAR):
                canal = self._chat_canal_admin(cursor, user, int(id_canal))  # conversa direta não entra (404)
                if normalize_text(canal["unidade"]) not in self._chat_unidade_ativa(cursor, user, operacao):  # relatório só da operação ativa
                    raise _http(status.HTTP_404_NOT_FOUND, "Canal não encontrado.")
            else:
                raise _http(status.HTTP_403_FORBIDDEN, ACCESS_DENIED_MESSAGE)
            if canal.get("tipo") == "direta":
                raise _http(status.HTTP_422_UNPROCESSABLE_CONTENT, "Conversa direta não tem relatório de leitura.")
            self._chat_anexar_acesso(cursor, [canal])  # (re)carrega as pessoas e equipes escolhidas do canal
            cursor.execute(
                "SELECT u.id_usuario, u.login, u.email, u.nome, u.sobrenome, u.cargo, u.perfil_id, u.id_equipe FROM dbo.usuarios_operacoes uo "
                "JOIN dbo.usuarios u ON u.id_usuario = uo.id_usuario WHERE uo.operacao = ? AND u.status = 'Ativo'",
                (canal["unidade"],),
            )
            esperados = {}
            for i, login, email, nome, sobrenome, cargo, perfil, id_equipe in cursor.fetchall():
                login = normalize_text(login) or normalize_text(email)
                quem = r.Quem(int(i), int(id_equipe) if id_equipe is not None else None)
                if login == normalize_text(autor) or not r.ve_o_canal(normalize_text(perfil), canal, quem):
                    continue
                esperados[login] = {"id": int(i), "nome": _nome(nome, sobrenome, login), "cargo": normalize_text(cargo)}
            cursor.execute(
                "SELECT c.usuario, c.primeira_leitura_em, c.ativo, u.nome, u.sobrenome, u.cargo FROM dbo.chat_curtidas c "
                "LEFT JOIN dbo.usuarios u ON u.login = c.usuario WHERE c.id_mensagem = ? ORDER BY c.primeira_leitura_em",
                (int(id_mensagem),),
            )
            # Leu = confirmou ao menos uma vez (a primeira confirmação fica mesmo se a pessoa descurtiu depois).
            leram, lidos = [], set()
            for login, primeira, ativo, nome, sobrenome, cargo in cursor.fetchall():
                login = normalize_text(login)
                lidos.add(login)
                base = esperados.get(login) or {"id": None, "nome": _nome(nome, sobrenome, login), "cargo": normalize_text(cargo)}
                leram.append({**base, "leu_em": _utc(primeira), "curtida_ativa": bool(ativo)})
            nao_leram = sorted((p for login, p in esperados.items() if login not in lidos), key=lambda p: p["nome"].casefold())
            return {
                "mensagem": {"id": int(id_mensagem), "autor": normalize_text(autor_nome), "criado_em": _utc(criado_em),
                             "trecho": "" if apagada is not None else r.citacao(texto)},
                "canal": {"id": int(canal["id_canal"]), "nome": normalize_text(canal["nome"]), "unidade": canal["unidade"],
                          "unidade_nome": canal.get("unidade_nome") or canal["unidade"]},
                "total_esperado": len(esperados),
                "leram": leram,
                "nao_leram": nao_leram,
            }
        finally:
            conn.close()

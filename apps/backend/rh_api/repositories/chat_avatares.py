"""Chat: avatar ilustrado de cada pessoa (o mesmo que ela escolhe em Configurações). Só o CÓDIGO (avatar-NN) passa pelo servidor;
a imagem é um arquivo do próprio Conecta. Quem não escolheu fica sem código e a tela mostra as iniciais."""

from __future__ import annotations

import re

from ..services.helpers import normalize_text

_CODIGO = re.compile(r"^avatar-(0[1-9]|[12]\d|3\d|40)$")


def _valido(valor) -> str:
    texto = normalize_text(valor).lower() if valor else ""
    return texto if _CODIGO.fullmatch(texto) else ""


class ChatAvataresRepositoryMixin:
    @staticmethod
    def _chat_avatares_por_id(cursor, ids) -> dict[int, str]:
        ids = sorted({int(i) for i in ids if i})
        if not ids:
            return {}
        cursor.execute(
            "SELECT id_usuario, avatar_ilustrado FROM dbo.usuarios "  # nosec B608
            f"WHERE id_usuario IN ({','.join('?' for _ in ids)})", tuple(ids),
        )
        return {int(i): _valido(a) for i, a in cursor.fetchall()}

    @staticmethod
    def _chat_anexar_avatares(cursor, mensagens: list[dict]) -> None:
        """`autor_avatar` em cada mensagem (pelo login de quem escreveu)."""
        for m in mensagens:
            m["autor_avatar"] = ""
        logins = sorted({m["autor_login"] for m in mensagens if m.get("autor_login")})
        if not logins:
            return
        cursor.execute(
            "SELECT login, avatar_ilustrado FROM dbo.usuarios "  # nosec B608
            f"WHERE login IN ({','.join('?' for _ in logins)})", tuple(logins),
        )
        por_login = {normalize_text(lg): _valido(a) for lg, a in cursor.fetchall()}
        for m in mensagens:
            m["autor_avatar"] = por_login.get(m["autor_login"], "")

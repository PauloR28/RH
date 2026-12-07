"""Chat interno, Etapa 6 (13/nov/2026): busca de mensagens e abrir a conversa no ponto da mensagem.

  * Procura SÓ nos canais e conversas diretas que a pessoa vê agora (mesmas regras das outras rotas: Unidade, função Chat
    ligada, quem vê o canal, membros da DM). Mensagem apagada não aparece; nome de anexo bloqueado não é procurado.
  * Sem diferenciar maiúscula/acento: `COLLATE Latin1_General_CI_AI` no LIKE (sem índice full-text, que o SQL Express pode
    não ter), com `%`, `_` e `[` escapados. Filtra antes pelos canais permitidos e pelo período (padrão: últimos 30 dias; `dias` = 90/365/0 amplia, 0 = tudo).
  * Mais recentes primeiro, páginas de 20 (até 50 com `por_pagina`) com cursor (`antes_de` = id da última mensagem da página anterior).
  * O trecho (~140 caracteres em volta do termo) volta com as posições do termo para a tela destacar.
"""

from __future__ import annotations

import unicodedata
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status

from ..services import chat_regras as r
from ..services.helpers import normalize_text, rows_to_dicts

TAMANHO_PAGINA_BUSCA = 20
MINIMO_TERMO = 2
DIAS_PADRAO = 30
DIAS_PERMITIDOS = (30, 90, 365, 0)  # 0 = tudo
PAGINA_MAXIMA = 50
TAMANHO_TRECHO = 140
EM_VOLTA = 25
_COLLATE = "Latin1_General_CI_AI"


def _http(codigo: int, detalhe: str) -> HTTPException:
    return HTTPException(status_code=codigo, detail=detalhe)


def _utc(valor) -> str | None:
    return valor.replace(tzinfo=None).isoformat(timespec="seconds") + "Z" if isinstance(valor, datetime) else None


def escapar_like(termo: str) -> str:
    """Escapa os curingas do LIKE do SQL Server (ESCAPE '\\'): \\ % _ [ viram literais."""
    return "".join("\\" + c if c in "\\%_[" else c for c in termo)


def _sem_acento(c: str) -> str:
    """1 caractere -> 1 caractere minúsculo sem acento (mantém as posições alinhadas com o texto original)."""
    base = unicodedata.normalize("NFD", c)[0]
    minusculo = base.lower()
    return minusculo if len(minusculo) == 1 else base


def trecho_com_destaques(texto: str, termo: str, tamanho: int = TAMANHO_TRECHO) -> tuple[str, list[list[int]]]:
    """Trecho de ~`tamanho` caracteres em volta da 1ª ocorrência e as posições [início, fim) de cada ocorrência no trecho.
    Comparação sem maiúscula/acento, igual à do banco."""
    texto = " ".join(str(texto or "").split())
    alvo = "".join(_sem_acento(c) for c in termo)
    normal = "".join(_sem_acento(c) for c in texto)
    primeira = normal.find(alvo) if alvo else -1
    if primeira < 0:
        corte = texto[:tamanho]
        return (corte + ("…" if len(texto) > tamanho else "")), []
    inicio = max(0, primeira - (tamanho - len(alvo)) // 2)
    fim = min(len(texto), inicio + tamanho)
    inicio = max(0, fim - tamanho)
    prefixo = "…" if inicio > 0 else ""
    trecho = prefixo + texto[inicio:fim] + ("…" if fim < len(texto) else "")
    destaques, pos = [], normal.find(alvo, inicio)
    while 0 <= pos and pos + len(alvo) <= fim:
        destaques.append([pos - inicio + len(prefixo), pos - inicio + len(prefixo) + len(alvo)])
        pos = normal.find(alvo, pos + len(alvo))
    return trecho, destaques


class ChatBuscaRepositoryMixin:
    def _chat_conversas_visiveis(self, cursor, user, operacao: str | None = None) -> dict[int, dict]:
        """{id_canal: {nome, tipo, unidade, unidade_nome, pessoa?}} de tudo que a pessoa vê agora (canais + DMs)."""
        vistas = {int(c["id_canal"]): {"id": int(c["id_canal"]), "nome": normalize_text(c["nome"]), "tipo": normalize_text(c["tipo"]) or "conversa",
                                       "unidade": c["unidade"], "unidade_nome": c.get("unidade_nome") or c["unidade"]}
                  for c in self._chat_canais_visiveis(cursor, user, operacao)}
        if hasattr(self, "_chat_dms"):
            for d in self._chat_dms(cursor, user, operacao):
                vistas[d["id_canal"]] = {"id": d["id_canal"], "nome": d["outro"]["nome_completo"], "tipo": "direta",
                                         "unidade": d["unidade"], "unidade_nome": d["unidade_nome"]}
        return vistas

    def chat_buscar(self, user, termo: str, *, canal: int | None = None, antes_de: int | None = None, desde: str | None = None,
                    operacao: str | None = None, dias: int | None = None, por_pagina: int | None = None) -> dict:
        self._chat_exigir_permissao(user)
        termo = " ".join(str(termo or "").split())
        if len(termo) < MINIMO_TERMO:
            raise _http(status.HTTP_422_UNPROCESSABLE_CONTENT, f"Digite ao menos {MINIMO_TERMO} letras para buscar.")
        if dias is not None and int(dias) not in DIAS_PERMITIDOS:
            raise _http(status.HTTP_422_UNPROCESSABLE_CONTENT, "Período inválido (use 30, 90, 365 ou 0 para tudo).")
        dias = DIAS_PADRAO if dias is None else int(dias)
        tamanho = TAMANHO_PAGINA_BUSCA if por_pagina is None else max(1, min(int(por_pagina), PAGINA_MAXIMA))
        if desde:
            try:
                limite = datetime.fromisoformat(str(desde)[:10])
            except ValueError as exc:
                raise _http(status.HTTP_422_UNPROCESSABLE_CONTENT, "Data inválida em 'desde' (use AAAA-MM-DD).") from exc
        elif dias == 0:
            limite = datetime(2000, 1, 1)
        else:
            limite = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=dias)
        limitado = not desde and dias != 0
        conn, cursor = self._chat_abrir()
        try:
            vistas = self._chat_conversas_visiveis(cursor, user, operacao)
            ids = [int(canal)] if canal else list(vistas)
            ids = [i for i in ids if i in vistas]  # canal que a pessoa não vê: simplesmente nada encontrado
            if not ids:
                return {"termo": termo, "resultados": [], "proximo": None, "dias": dias, "limitado": limitado}
            padrao = f"%{escapar_like(termo)}%"
            marcadores = ",".join("?" for _ in ids)
            filtro_cursor = " AND m.id_mensagem < ?" if antes_de else ""
            cursor.execute(
                f"SELECT TOP ({tamanho + 1}) m.id_mensagem, m.id_canal, m.autor_nome, m.autor_cargo, m.texto, m.criado_em, "
                "a.nome_original AS anexo_nome "
                "FROM dbo.chat_mensagens m LEFT JOIN dbo.chat_anexos a ON a.id_mensagem = m.id_mensagem AND a.situacao <> 'bloqueado' "
                f"WHERE m.id_canal IN ({marcadores}) AND m.apagado_em IS NULL AND m.criado_em >= ?{filtro_cursor} "
                f"AND (m.texto COLLATE {_COLLATE} LIKE ? ESCAPE '\\' OR a.nome_original COLLATE {_COLLATE} LIKE ? ESCAPE '\\') "
                "ORDER BY m.id_mensagem DESC",
                (*ids, limite, *([int(antes_de)] if antes_de else []), padrao, padrao),
            )
            linhas = rows_to_dicts(cursor, cursor.fetchall())
        finally:
            conn.close()
        tem_mais = len(linhas) > tamanho
        linhas = linhas[:tamanho]
        resultados = []
        for x in linhas:
            texto = str(x.get("texto") or "")
            trecho, destaques = trecho_com_destaques(texto, termo)
            anexo = normalize_text(x.get("anexo_nome"))
            if not destaques and anexo:  # achou pelo nome do anexo
                trecho, destaques = trecho_com_destaques(anexo, termo)
            resultados.append({
                "id": int(x["id_mensagem"]),
                "canal": vistas[int(x["id_canal"])],
                "autor": normalize_text(x.get("autor_nome")),
                "cargo": normalize_text(x.get("autor_cargo")),
                "criado_em": _utc(x.get("criado_em")),
                "trecho": trecho,
                "destaques": destaques,
                "no_anexo": bool(anexo) and not trecho_com_destaques(texto, termo)[1],
            })
        return {"termo": termo, "resultados": resultados, "proximo": resultados[-1]["id"] if tem_mais and resultados else None,
                "dias": dias, "limitado": limitado}

    def chat_mensagens_em_volta(self, user, id_canal: int, id_mensagem: int, operacao: str | None = None) -> dict:
        """Abre a conversa no ponto da mensagem: 25 antes, a própria e 25 depois (só de canal/DM que a pessoa vê)."""
        conn, cursor = self._chat_abrir()
        try:
            canal = self._chat_canal(cursor, user, id_canal, operacao)
            base = self._SQL_MENSAGEM[len("SELECT "):]
            cursor.execute(f"SELECT TOP ({EM_VOLTA + 2}) " + base + "WHERE m.id_canal = ? AND m.id_mensagem <= ? ORDER BY m.id_mensagem DESC",
                           (int(canal["id_canal"]), int(id_mensagem)))
            antes = rows_to_dicts(cursor, cursor.fetchall())
            if not antes or int(antes[0]["id_mensagem"]) != int(id_mensagem):
                raise _http(status.HTTP_404_NOT_FOUND, "Mensagem não encontrada nesta conversa.")
            cursor.execute(f"SELECT TOP ({EM_VOLTA + 1}) " + base + "WHERE m.id_canal = ? AND m.id_mensagem > ? ORDER BY m.id_mensagem ASC",
                           (int(canal["id_canal"]), int(id_mensagem)))
            depois = rows_to_dicts(cursor, cursor.fetchall())
            tem_mais, tem_depois = len(antes) > EM_VOLTA + 1, len(depois) > EM_VOLTA
            linhas = list(reversed(antes[:EM_VOLTA + 1])) + depois[:EM_VOLTA]
            mensagens = [self._chat_saida(x) for x in linhas]
            if hasattr(self, "_chat_com_curtidas"):
                self._chat_com_curtidas(cursor, user, mensagens)
            return {"id_canal": int(canal["id_canal"]), "mensagens": mensagens, "tem_mais": tem_mais, "tem_depois": tem_depois,
                    "em_volta_de": int(id_mensagem)}
        finally:
            conn.close()

    _ = r  # regras usadas pelos mixins irmãos (exigir permissão, canais visíveis)

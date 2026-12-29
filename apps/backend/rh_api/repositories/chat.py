"""Chat interno, Etapa 1 (13/nov/2026): canais por Unidade, mensagens e leitura. Regras em services/chat_regras.py e
schema em repositories/chat_schema.py (V072).

Toda checagem é no servidor: permissão `chat.usar`, escopo de Unidade (Administrador/Gestor = todas; os demais só as
vinculadas), função "chat" ligada na Unidade e quem pode enviar. Canal fora do escopo responde 404 (não revela que existe).
Datas em UTC no banco; saem em ISO com "Z" e a tela converte para a hora local.
"""

from __future__ import annotations

import threading
import time
from datetime import datetime, timedelta
from typing import Any

from fastapi import HTTPException, status

from ..rbac import ACCESS_DENIED_MESSAGE
from ..services import chamados_storage as storage_base
from ..services import chat_anexos as anexos
from ..services import chat_regras as r
from ..services.helpers import normalize_text, rows_to_dicts
from .chat_acesso import ChatAcessoRepositoryMixin
from .chat_acesso_schema import ensure_chat_acesso
from .chat_avatares import ChatAvataresRepositoryMixin
from .chat_avatares import _valido as _valido_avatar
from .chat_canais_proprios_schema import ensure_chat_canais_proprios
from .chat_dm_especificas_schema import ensure_chat_dm_especificas
from .chat_icone_schema import ensure_chat_icone
from .chat_mencoes import ChatMencoesRepositoryMixin
from .chat_mencoes_schema import ensure_chat_mencoes
from .chat_moderacao_schema import ensure_chat_moderacao
from .chat_schema import SQL_SEMEAR_GERAL, ensure_chat_schema
from .chat_schema_v073 import SQL_MARCAR_GERAL, ensure_chat_v073
from .chat_schema_v074 import ensure_chat_v074
from .chat_schema_v075 import ensure_chat_v075
from .chat_schema_v076 import ensure_chat_v076
from .chat_schema_v077 import ensure_chat_v077

# Como SQL_SEMEAR_GERAL, mas reconhece o Geral renomeado (padrao = 1): sem isso, renomear criaria outro "Geral" na Unidade.
SQL_SEMEAR_GERAL_V073 = SQL_SEMEAR_GERAL.replace("AND c.nome = N'Geral')", "AND (c.nome = N'Geral' OR c.padrao = 1))")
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


_COLUNAS_CANAL = "id_canal, unidade, nome, tipo, quem_envia, quem_ve, permite_anexos, padrao, ativo, arquivado_em, criado_por_id, fechado_em"


class ChatRepositoryMixin(ChatAcessoRepositoryMixin, ChatMencoesRepositoryMixin, ChatAvataresRepositoryMixin):
    # ------------------------------------------------------------------ infraestrutura
    def _chat_garantir_schema(self, cursor) -> None:
        """Se a V072 ainda não rodou neste ambiente (servidor ligado antes do deploy), aplica na primeira necessidade."""
        if getattr(type(self), "_chat_v072_ok", False):
            return
        cursor.execute(
            "SELECT OBJECT_ID('dbo.chat_canais', 'U'), OBJECT_ID('dbo.chat_mensagens', 'U'), OBJECT_ID('dbo.chat_leitura', 'U'), "
            "OBJECT_ID('dbo.chat_mensagens_historico', 'U'), COL_LENGTH('dbo.chat_canais', 'padrao'), OBJECT_ID('dbo.chat_anexos', 'U'), "
            "OBJECT_ID('dbo.chat_canal_membros', 'U'), OBJECT_ID('dbo.chat_curtidas', 'U'), OBJECT_ID('dbo.chat_config', 'U'), "
            "COL_LENGTH('dbo.chat_canais', 'criado_por_id'), COL_LENGTH('dbo.chat_canais', 'fechado_em'), OBJECT_ID('dbo.chat_canal_acesso', 'U'), OBJECT_ID('dbo.chat_mensagem_mencoes', 'U'), COL_LENGTH('dbo.chat_unidade_config', 'icone'), COL_LENGTH('dbo.chat_unidade_config', 'dm_pessoas')"
        )
        linha = cursor.fetchone()
        if any(v is None for v in linha[:3]):
            ensure_chat_schema(cursor)
            cursor.connection.commit()
        if any(v is None for v in linha[3:5]):  # V073 (Etapa 2)
            ensure_chat_v073(cursor)
            cursor.connection.commit()
        if linha[5] is None:  # V074 (Etapa 3, anexos)
            ensure_chat_v074(cursor)
            cursor.connection.commit()
        if linha[6] is None:  # V075 (Etapa 4, conversa direta)
            ensure_chat_v075(cursor)
            cursor.connection.commit()
        if linha[7] is None:  # V076 (Etapa 5, curtir = li)
            ensure_chat_v076(cursor)
            cursor.connection.commit()
        if linha[8] is None:  # V077 (Etapa 7, prazo de guarda)
            ensure_chat_v077(cursor)
            cursor.connection.commit()
        if linha[9] is None:  # V089 (canais pela liderança: dono do canal e permissões)
            ensure_chat_canais_proprios(cursor)
            cursor.connection.commit()
        if linha[10] is None:  # V094 (moderação: canal fechado, exclusão por moderador e permissões)
            ensure_chat_moderacao(cursor)
            cursor.connection.commit()
        if linha[11] is None:  # V095 (quem vê e quem envia por pessoa e por equipe)
            ensure_chat_acesso(cursor)
            cursor.connection.commit()
        if linha[12] is None:  # V096 (marcar pessoas com @)
            ensure_chat_mencoes(cursor)
            cursor.connection.commit()
        if linha[13] is None:  # V097 (ícone do topo por operação)
            ensure_chat_icone(cursor)
            cursor.connection.commit()
        if linha[14] is None:  # V100 (conversa direta "Pessoas específicas")
            ensure_chat_dm_especificas(cursor)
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
            cursor.execute(SQL_SEMEAR_GERAL_V073)
            cursor.execute(SQL_MARCAR_GERAL)  # o "Geral" novo já nasce protegido (padrao = 1)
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

    def _chat_unidade_ativa(self, cursor, user, operacao: str | None) -> dict[str, str]:
        """{chave: nome} da ÚNICA Unidade em que o Chat vale agora (seletor de operação do Conecta, 07/12/2026).

        Com `operacao` informada: tem de estar no escopo da pessoa (senão 404, sem revelar que existe). Sem `operacao`: só
        vale se a pessoa tem exatamente 1 Unidade com o Chat ligado; com várias, não devolve nenhuma (nunca mistura operações).
        """
        base = self._chat_unidades(cursor, user)
        chave = normalize_text(operacao).upper()
        if chave:
            achada = next((u for u in base if u.upper() == chave), None)
            if achada is None:
                raise _http(status.HTTP_404_NOT_FOUND, "Operação não encontrada.")
            return {achada: base[achada]}
        ligadas = {u: n for u, n in base.items() if self._chat_funcao_ligada(u)}
        return ligadas if len(ligadas) == 1 else {}

    @staticmethod
    def _chat_funcao_ligada(unidade: str) -> bool:
        from ..services import acesso, acesso_cache

        try:
            return acesso.funcao_ligada_na_unidade(r.FUNCAO_CHAT, unidade, acesso_cache.modulo_da_unidade(unidade))
        except Exception:  # noqa: BLE001 - na dúvida o Chat fica desligado (começa desligado em toda Unidade)
            return False

    def _chat_canais_visiveis(self, cursor, user, operacao: str | None = None) -> list[dict]:
        unidades = self._chat_unidade_ativa(cursor, user, operacao)
        unidades = {u: n for u, n in unidades.items() if self._chat_funcao_ligada(u)}
        if not unidades:
            return []
        self._chat_semear_geral(cursor)
        marcadores = ",".join("?" for _ in unidades)
        cursor.execute(
            f"SELECT {_COLUNAS_CANAL} FROM dbo.chat_canais WHERE ativo = 1 AND arquivado_em IS NULL AND tipo <> 'direta' AND unidade IN ({marcadores}) "
            "ORDER BY unidade, padrao DESC, nome",
            tuple(unidades),
        )
        # Vê o canal quem é de um dos perfis escolhidos (ou todos da Unidade, sem escolha). Vale para todos os perfis.
        todos = rows_to_dicts(cursor, cursor.fetchall())
        quem = self._chat_quem_de(cursor, user, todos)  # também anexa as pessoas/equipes escolhidas em cada canal
        canais = [c for c in todos if r.ve_o_canal(user.perfil, c, quem)]
        for c in canais:
            c["unidade"] = normalize_text(c["unidade"])
            c["unidade_nome"] = unidades.get(c["unidade"], c["unidade"])
        ordem = list(unidades)
        canais.sort(key=lambda c: (ordem.index(c["unidade"]) if c["unidade"] in ordem else 999, 0 if c.get("padrao") else 1, c["nome"]))
        return canais

    def _chat_canal(self, cursor, user, id_canal: int, operacao: str | None = None) -> dict:
        """Canal/DM que a pessoa vê NA operação ativa; de outra operação (ou fora do escopo) = 404."""
        self._chat_exigir_permissao(user)
        for canal in self._chat_canais_visiveis(cursor, user, operacao):
            if int(canal["id_canal"]) == int(id_canal):
                return canal
        dm = self._chat_dm_do_usuario(cursor, user, id_canal, operacao) if hasattr(self, "_chat_dm_do_usuario") else None
        if dm:
            return dm  # conversa direta: só as 2 pessoas chegam aqui
        raise _http(status.HTTP_404_NOT_FOUND, "Canal não encontrado.")

    @staticmethod
    def _chat_nomes_perfis(cursor) -> dict[str, str]:
        """{id_perfil: nome} dos perfis ativos (para "Só Supervisor e Gestor enviam")."""
        cursor.execute("SELECT id_perfil, nome FROM dbo.perfis WHERE ativo = 1")
        return {normalize_text(i): normalize_text(n) or normalize_text(i) for i, n in cursor.fetchall() if normalize_text(i)}

    @staticmethod
    def _chat_canal_saida(c: dict, nomes_perfis: dict[str, str]) -> dict:
        def lista(perfis):
            if perfis is None:
                return None
            return [{"id": p, "nome": nomes_perfis.get(p, p)} for p in sorted(perfis, key=lambda x: nomes_perfis.get(x, x))]

        tipo = normalize_text(c["tipo"]) or "conversa"
        quem_envia = r.perfis_que_enviam(c.get("quem_envia"))
        return {
            "id": int(c["id_canal"]),
            "nome": normalize_text(c["nome"]),
            "unidade": c["unidade"],
            "unidade_nome": c.get("unidade_nome") or c["unidade"],
            "tipo": tipo,
            "padrao": bool(c.get("padrao")),
            "quem_ve": lista(r.perfis_que_veem(c.get("quem_ve"))),
            "quem_envia": lista(quem_envia),
            "todos_enviam": quem_envia is None and tipo == "conversa",
            "permite_anexos": bool(c.get("permite_anexos", True)),
            "arquivado": c.get("arquivado_em") is not None or not c.get("ativo", True),
            "fechado": c.get("fechado_em") is not None,
            # V095: pessoas e equipes escolhidas (além dos cargos acima). A tela monta os nomes com a lista da operação.
            "ve_pessoas": sorted(r._escolhidos(c, "ve")[0]), "ve_equipes": sorted(r._escolhidos(c, "ve")[1]),
            "envia_pessoas": sorted(r._escolhidos(c, "envia")[0]), "envia_equipes": sorted(r._escolhidos(c, "envia")[1]),
        }

    def _chat_dm_com_avatar(self, d: dict, nao_lidas: dict, avatares: dict) -> dict:
        saida = {**self._chat_dm_saida(d), "nao_lidas": nao_lidas.get(d["id_canal"], 0)}
        saida["pessoa"] = {**saida["pessoa"], "avatar": avatares.get(int(d["outro"]["id"]), "")}
        return saida

    @staticmethod
    def _chat_pessoas(c: dict, pessoas: dict[tuple[str, str], int], roster: list[dict] | None = None) -> int:
        """Pessoas ativas da Unidade que veem o canal (todas, ou só as dos perfis escolhidos). Com pessoas ou equipes
        escolhidas, conta uma a uma (`roster`)."""
        if roster is not None and ChatRepositoryMixin._chat_tem_acesso_escolhido([c]):
            return sum(1 for p in roster if r.ve_o_canal(p["perfil"], c, r.Quem(p["id"], p["equipe"])))
        perfis = r.perfis_que_veem(c.get("quem_ve"))
        return sum(n for (u, perfil), n in pessoas.items() if u == c["unidade"] and (perfis is None or perfil in perfis))

    def chat_ids_canais(self, user, operacao: str | None = None) -> list[int]:
        """Canais que a conexão em tempo real desta pessoa pode receber (recalculado periodicamente pelo /chat/ws)."""
        if not user.has_permission(r.PERMISSAO_USAR):
            return []
        conn, cursor = self._chat_abrir()
        try:
            ids = [int(c["id_canal"]) for c in self._chat_canais_visiveis(cursor, user, operacao)]
            if hasattr(self, "_chat_dms"):
                ids += [d["id_canal"] for d in self._chat_dms(cursor, user, operacao)]
            return ids
        finally:
            conn.close()

    # ------------------------------------------------------------------ canais
    def chat_listar_canais(self, user, operacao: str | None = None) -> dict:
        self._chat_exigir_permissao(user)
        conn, cursor = self._chat_abrir()
        try:
            canais = self._chat_canais_visiveis(cursor, user, operacao)
            dms = self._chat_dms(cursor, user, operacao) if hasattr(self, "_chat_dms") else []
            dm_disponivel = bool(self._chat_unidades_dm(cursor, user, operacao)) if hasattr(self, "_chat_unidades_dm") else False
            nao_lidas: dict[int, int] = {}
            pessoas: dict[tuple[str, str], int] = {}
            nomes_perfis = self._chat_nomes_perfis(cursor)
            pendentes: dict[int, int] = {}
            if canais or dms:
                ids = [int(c["id_canal"]) for c in canais] + [d["id_canal"] for d in dms]
                marcadores = ",".join("?" for _ in ids)
                cursor.execute(
                    "SELECT m.id_canal, COUNT(*) FROM dbo.chat_mensagens m "
                    "LEFT JOIN dbo.chat_leitura l ON l.id_canal = m.id_canal AND l.usuario = ? "
                    f"WHERE m.id_canal IN ({marcadores}) AND m.id_mensagem > ISNULL(l.ultima_mensagem_lida, 0) "
                    "AND m.apagado_em IS NULL AND m.autor_login <> ? GROUP BY m.id_canal",
                    (user.username, *ids, user.username),
                )
                nao_lidas = {int(c): int(n) for c, n in cursor.fetchall()}
            avatares_dm = self._chat_avatares_por_id(cursor, [d["outro"]["id"] for d in dms])
            mencoes_nao_lidas = self._chat_mencoes_nao_lidas(cursor, user, [int(c["id_canal"]) for c in canais])
            comunicados = [int(c["id_canal"]) for c in canais if normalize_text(c["tipo"]) == "comunicados"]
            pendentes = self._chat_pendentes(cursor, user.username, comunicados) if hasattr(self, "_chat_pendentes") else {}
            if canais:
                unidades = sorted({c["unidade"] for c in canais})
                marcadores = ",".join("?" for _ in unidades)
                cursor.execute(
                    "SELECT uo.operacao, u.perfil_id, COUNT(DISTINCT uo.id_usuario) FROM dbo.usuarios_operacoes uo "
                    "JOIN dbo.usuarios u ON u.id_usuario = uo.id_usuario "
                    f"WHERE uo.operacao IN ({marcadores}) AND u.status = 'Ativo' GROUP BY uo.operacao, u.perfil_id",
                    tuple(unidades),
                )
                pessoas = {(normalize_text(u), normalize_text(pf)): int(n) for u, pf, n in cursor.fetchall()}
            escolhidos = self._chat_tem_acesso_escolhido(canais) if canais else False
            quem = self._chat_quem(cursor, user) if escolhidos else None
            roster = self._chat_roster(cursor, sorted({c["unidade"] for c in canais})) if escolhidos else {}
            icones = self._chat_icones(cursor, sorted({c["unidade"] for c in canais}))
            return {
                "icone": next((icones[c["unidade"]] for c in canais if icones.get(c["unidade"])), r.ICONE_CHAT_PADRAO),
                "eu": {"id": int(getattr(user, "id_usuario", 0) or 0) or None, "login": user.username, "nome": _nome(user), "cargo": _cargo(user), "iniciais": r.iniciais(_nome(user)),
                        "avatar": _valido_avatar(getattr(user, "avatar_ilustrado", ""))},
                "prazo_edicao_minutos": r.PRAZO_EDICAO_MINUTOS,
                "canais": [
                    {
                        **self._chat_canal_saida(c, nomes_perfis),
                        "pode_enviar": r.pode_enviar(user.perfil, c, quem),
                        "pode_editar": self._chat_pode_editar_proprio(user, c),
                        "nao_lidas": nao_lidas.get(int(c["id_canal"]), 0),
                        "mencoes_nao_lidas": mencoes_nao_lidas.get(int(c["id_canal"]), 0),
                        "pendentes": pendentes.get(int(c["id_canal"]), 0),  # Comunicados esperando a minha curtida (= li)
                        "pessoas": self._chat_pessoas(c, pessoas, roster.get(c["unidade"])),
                    }
                    for c in canais
                ],
                # Conversas diretas (Etapa 4): a seção some quando nenhuma Unidade da pessoa permite DM.
                "dm_disponivel": dm_disponivel,
                "diretas": [self._chat_dm_com_avatar(d, nao_lidas, avatares_dm) for d in dms],
            }
        finally:
            conn.close()

    # ------------------------------------------------------------------ mensagens
    _SQL_MENSAGEM = (
        "SELECT m.id_mensagem, m.id_canal, m.autor_login, m.autor_nome, m.autor_cargo, m.texto, m.responde_a, "
        "m.criado_em, m.editado_em, m.apagado_em, r.autor_nome AS cita_autor, r.texto AS cita_texto, r.apagado_em AS cita_apagada, "
        "a.id_anexo, a.nome_original AS anexo_nome, a.mime AS anexo_mime, a.tamanho AS anexo_tamanho, a.situacao AS anexo_situacao "
        "FROM dbo.chat_mensagens m LEFT JOIN dbo.chat_mensagens r ON r.id_mensagem = m.responde_a "
        "LEFT JOIN dbo.chat_anexos a ON a.id_mensagem = m.id_mensagem "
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
            "autor_avatar": "",
            "texto": "" if apagada else str(linha.get("texto") or ""),
            "apagada": apagada,
            "editada": linha.get("editado_em") is not None,
            "criado_em": _utc(linha.get("criado_em")),
            # Até quando o autor pode editar (a tela esconde o botão depois; o servidor confere no relógio do banco).
            "pode_editar_ate": _utc(linha["criado_em"] + timedelta(minutes=r.PRAZO_EDICAO_MINUTOS))
            if isinstance(linha.get("criado_em"), datetime) else None,
            "responde_a": cita,
            "curtidas": 0,
            "curti": False,
            "mencoes": [],
            "anexo": None if apagada or not linha.get("id_anexo") else {
                "id": int(linha["id_anexo"]),
                "nome": normalize_text(linha.get("anexo_nome")),
                "mime": normalize_text(linha.get("anexo_mime")),
                "tamanho": int(linha.get("anexo_tamanho") or 0),
                "situacao": normalize_text(linha.get("anexo_situacao")) or anexos.SITUACAO_ANALISE,
            },
        }

    def chat_mensagens(self, user, id_canal: int, antes_de: int | None = None, limite: int | None = None,
                       operacao: str | None = None) -> dict:
        tamanho = r.limite_pagina(limite if limite is not None else r.TAMANHO_PAGINA)
        conn, cursor = self._chat_abrir()
        try:
            canal = self._chat_canal(cursor, user, id_canal, operacao)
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
            mensagens = [self._chat_saida(x) for x in linhas]
            if hasattr(self, "_chat_com_curtidas"):
                self._chat_com_curtidas(cursor, user, mensagens)  # curtidas (total) e se eu curti
            self._chat_anexar_mencoes(cursor, mensagens)
            self._chat_anexar_avatares(cursor, mensagens)
            return {"id_canal": int(canal["id_canal"]), "mensagens": mensagens, "tem_mais": tem_mais}
        finally:
            conn.close()

    def chat_enviar(self, user, id_canal: int, texto: Any, responde_a: int | None = None,
                    anexo: tuple[str, bytes] | None = None, operacao: str | None = None, mencoes: list[int] | None = None) -> dict:
        """Mensagem com texto e, opcionalmente, 1 anexo (Etapa 3). Com anexo o texto é opcional. O anexo nasce "em análise";
        a análise (antivírus) roda depois, fora do pedido: `chat_anexo_analisar`."""
        validado = anexos.validar(*anexo) if anexo else None  # 422 com o motivo, antes de tocar no banco
        # Imagem: girada, no máximo 1600 px e sem metadados — também antes do banco (imagem inválida ou bomba = 422).
        conteudo_anexo = anexos.preparar_imagem(validado.extensao, validado.conteudo) if validado else None
        try:
            limpo = "" if validado and not str(texto or "").strip() else r.normalizar_texto(texto)
        except r.TextoInvalido as exc:
            raise _http(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
        conn, cursor = self._chat_abrir()
        chave_gravada = None
        try:
            canal = self._chat_canal(cursor, user, id_canal, operacao)  # canal de outra operação: recusa, nunca troca de canal
            if canal.get("fechado_em") is not None:
                raise _http(status.HTTP_403_FORBIDDEN, "Este canal está fechado: ninguém envia mensagens.")
            if not r.pode_enviar(user.perfil, canal, self._chat_quem(cursor, user)):
                raise _http(status.HTTP_403_FORBIDDEN, "Neste canal só alguns perfis podem escrever.")
            if validado and not canal.get("permite_anexos", True):
                raise _http(status.HTTP_403_FORBIDDEN, "Este canal não aceita anexos.")
            marcados = self._chat_validar_mencoes(cursor, user, canal, mencoes)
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
            self._chat_gravar_mencoes(cursor, novo_id, marcados)
            if validado:
                chave_gravada = self._chat_gravar_anexo(cursor, novo_id, validado, conteudo_anexo)
            self._chat_gravar_leitura(cursor, user.username, int(canal["id_canal"]), novo_id)
            conn.commit()
            cursor.execute(self._SQL_MENSAGEM + "WHERE m.id_mensagem = ?", (novo_id,))
            saida = self._chat_saida(rows_to_dicts(cursor, cursor.fetchall())[0])
            self._chat_anexar_mencoes(cursor, [saida])
            self._chat_anexar_avatares(cursor, [saida])
            return saida
        except Exception:
            conn.rollback()
            if chave_gravada:  # o banco não gravou: o arquivo não pode ficar órfão na pasta
                anexos.armazenamento(self.settings).delete(chave_gravada)
            raise
        finally:
            conn.close()

    # ------------------------------------------------------------------ anexos (Etapa 3)
    def _chat_gravar_anexo(self, cursor, id_mensagem: int, validado, conteudo: bytes) -> str:
        """Grava o arquivo (imagem já reduzida e sem metadados) com nome interno UUID e registra "em análise". SHA-256 e tamanho
        são os do arquivo final gravado."""
        import hashlib

        chave = storage_base.nova_chave(validado.extensao)
        anexos.armazenamento(self.settings).put(chave, conteudo)
        cursor.execute(
            "INSERT INTO dbo.chat_anexos (id_mensagem, nome_original, chave, mime, tamanho, sha256, situacao) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (int(id_mensagem), validado.nome_original, chave, validado.mime, len(conteudo), hashlib.sha256(conteudo).hexdigest(),
             anexos.SITUACAO_ANALISE),
        )
        return chave

    def chat_anexo_analisar(self, id_anexo: int, *, analisar=None) -> dict | None:
        """Roda o antivírus no anexo "em análise" e grava o resultado. Ameaça: arquivo para a quarentena e aviso ao autor.
        Devolve a mensagem atualizada (para o aviso em tempo real) ou None se não havia nada a analisar."""
        conn, cursor = self._chat_abrir()
        try:
            cursor.execute(
                "SELECT a.chave, a.situacao, a.nome_original, a.id_mensagem, m.id_canal, m.autor_login "
                "FROM dbo.chat_anexos a JOIN dbo.chat_mensagens m ON m.id_mensagem = a.id_mensagem WHERE a.id_anexo = ?",
                (int(id_anexo),),
            )
            linha = cursor.fetchone()
            if not linha or normalize_text(linha[1]) != anexos.SITUACAO_ANALISE:
                return None
            chave, _sit, nome, id_mensagem, _canal, autor = linha
            caminho = anexos.armazenamento(self.settings)._caminho(chave)
            resultado = (analisar or anexos.analisar_arquivo)(caminho)
            if resultado.situacao == anexos.SITUACAO_BLOQUEADO:
                anexos.mover_para_quarentena(self.settings, chave)
            cursor.execute(
                "UPDATE dbo.chat_anexos SET situacao = ?, analise_detalhe = ?, analisado_em = SYSUTCDATETIME() "
                "WHERE id_anexo = ? AND situacao = 'analise'",
                (resultado.situacao, resultado.detalhe[:400], int(id_anexo)),
            )
            if resultado.situacao == anexos.SITUACAO_BLOQUEADO:
                from .onboarding import OnboardingRepositoryMixin  # helper de notificação reaproveitável (staticmethod)

                OnboardingRepositoryMixin._criar_notificacao(
                    cursor, destinatario_usuario=normalize_text(autor), titulo="Anexo bloqueado no Chat",
                    mensagem=f"O arquivo \"{normalize_text(nome)}\" foi bloqueado pelo antivírus e não ficou disponível. {resultado.detalhe}",
                    categoria="chat", entidade="chat_anexo", entidade_id=str(int(id_anexo)),
                )
            conn.commit()
            cursor.execute(self._SQL_MENSAGEM + "WHERE m.id_mensagem = ?", (int(id_mensagem),))
            saida = self._chat_saida(rows_to_dicts(cursor, cursor.fetchall())[0])
            self._chat_anexar_mencoes(cursor, [saida])
            self._chat_anexar_avatares(cursor, [saida])
            return saida
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def chat_anexo_para_baixar(self, user, id_anexo: int, operacao: str | None = None) -> dict:
        """Metadados + arquivo aberto, só para quem vê o canal (senão 404) e só depois de liberado pelo antivírus."""
        conn, cursor = self._chat_abrir()
        try:
            cursor.execute(
                "SELECT a.chave, a.situacao, a.nome_original, a.mime, a.tamanho, m.id_canal, m.apagado_em "
                "FROM dbo.chat_anexos a JOIN dbo.chat_mensagens m ON m.id_mensagem = a.id_mensagem WHERE a.id_anexo = ?",
                (int(id_anexo),),
            )
            linha = cursor.fetchone()
            if not linha:
                raise _http(status.HTTP_404_NOT_FOUND, "Arquivo não encontrado.")
            chave, situacao, nome, mime, tamanho, id_canal, apagada = linha
            canal = self._chat_canal(cursor, user, int(id_canal), operacao)  # não vê o canal: 404
            if apagada is not None:
                raise _http(status.HTTP_404_NOT_FOUND, "Arquivo não encontrado.")
            situacao = normalize_text(situacao)
            if situacao == anexos.SITUACAO_BLOQUEADO:
                raise _http(status.HTTP_403_FORBIDDEN, "Arquivo bloqueado pelo antivírus.")
            if situacao != anexos.SITUACAO_LIBERADO:
                raise _http(status.HTTP_409_CONFLICT, "O arquivo ainda está em análise. Tente de novo em instantes.")
        finally:
            conn.close()
        mime = normalize_text(mime)
        return {
            "nome": normalize_text(nome), "mime": mime, "tamanho": int(tamanho or 0), "id_canal": int(canal["id_canal"]),
            "inline": mime in anexos.MIMES_INLINE, "arquivo": anexos.armazenamento(self.settings).open(normalize_text(chave)),
        }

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

    def chat_marcar_lido(self, user, id_canal: int, ate_id: int | None = None, operacao: str | None = None) -> dict:
        conn, cursor = self._chat_abrir()
        try:
            canal = self._chat_canal(cursor, user, id_canal, operacao)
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

    # ------------------------------------------------------------------ editar (Etapa 2)
    def chat_editar(self, user, id_mensagem: int, texto: Any, operacao: str | None = None) -> dict:
        """Só o autor, até PRAZO_EDICAO_MINUTOS depois de enviar (relógio do banco). Guarda a versão anterior no histórico."""
        try:
            limpo = r.normalizar_texto(texto)
        except r.TextoInvalido as exc:
            raise _http(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
        conn, cursor = self._chat_abrir()
        try:
            cursor.execute(
                "SELECT id_canal, autor_login, texto, apagado_em, "
                "CASE WHEN criado_em >= DATEADD(MINUTE, -?, SYSUTCDATETIME()) THEN 1 ELSE 0 END AS no_prazo "
                "FROM dbo.chat_mensagens WHERE id_mensagem = ?",
                (r.PRAZO_EDICAO_MINUTOS, int(id_mensagem)),
            )
            linha = cursor.fetchone()
            if not linha:
                raise _http(status.HTTP_404_NOT_FOUND, "Mensagem não encontrada.")
            id_canal, autor, anterior, apagada, no_prazo = linha
            canal = self._chat_canal(cursor, user, int(id_canal), operacao)  # canal fora do escopo, da outra operação ou desligado: 404
            if normalize_text(autor) != user.username:
                raise _http(status.HTTP_403_FORBIDDEN, "Só quem escreveu a mensagem pode editá-la.")
            if apagada is not None:
                raise _http(status.HTTP_409_CONFLICT, "Esta mensagem foi apagada.")
            if not no_prazo:
                raise _http(status.HTTP_409_CONFLICT, f"O prazo para editar ({r.PRAZO_EDICAO_MINUTOS} minutos) já passou.")
            if canal.get("fechado_em") is not None:
                raise _http(status.HTTP_403_FORBIDDEN, "Este canal está fechado: ninguém envia mensagens.")
            if not r.pode_enviar(user.perfil, canal, self._chat_quem(cursor, user)):
                raise _http(status.HTTP_403_FORBIDDEN, "Neste canal você só lê.")
            if str(anterior or "") != limpo:
                cursor.execute(
                    "INSERT INTO dbo.chat_mensagens_historico (id_mensagem, texto_anterior, editado_por) VALUES (?, ?, ?)",
                    (int(id_mensagem), str(anterior or ""), user.username[:180]),
                )
                cursor.execute(
                    "UPDATE dbo.chat_mensagens SET texto = ?, editado_em = SYSUTCDATETIME() "
                    "WHERE id_mensagem = ? AND autor_login = ? AND apagado_em IS NULL AND criado_em >= DATEADD(MINUTE, -?, SYSUTCDATETIME())",
                    (limpo, int(id_mensagem), user.username, r.PRAZO_EDICAO_MINUTOS),
                )
                if cursor.rowcount == 0:  # o prazo venceu entre a leitura e a gravação
                    conn.rollback()
                    raise _http(status.HTTP_409_CONFLICT, f"O prazo para editar ({r.PRAZO_EDICAO_MINUTOS} minutos) já passou.")
                conn.commit()
            cursor.execute(self._SQL_MENSAGEM + "WHERE m.id_mensagem = ?", (int(id_mensagem),))
            saida = self._chat_saida(rows_to_dicts(cursor, cursor.fetchall())[0])
            if hasattr(self, "_chat_com_curtidas"):
                self._chat_com_curtidas(cursor, user, [saida])
            self._chat_anexar_mencoes(cursor, [saida])
            self._chat_anexar_avatares(cursor, [saida])
            return saida
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    # ------------------------------------------------------------------ administrar canais (Etapa 2; a tela vem depois)
    def _chat_exigir_admin(self, user) -> None:
        if not user.has_permission(r.PERMISSAO_ADMINISTRAR):
            raise _http(status.HTTP_403_FORBIDDEN, ACCESS_DENIED_MESSAGE)

    def _chat_unidade_admin(self, cursor, user, unidade: str) -> tuple[str, str]:
        """Unidade no escopo de quem administra (Administrador/Gestor: todas; demais: as vinculadas). Não exige a função
        ligada: dá para preparar os canais antes de a Unidade ligar o Chat."""
        chave = normalize_text(unidade)
        unidades = self._chat_unidades(cursor, user)
        if chave not in unidades:
            raise _http(status.HTTP_404_NOT_FOUND, "Unidade não encontrada no seu escopo.")
        return chave, unidades[chave]

    def _chat_pode_na_unidade(self, user, chave: str, unidade: str) -> bool:
        """Chaves de canal pela liderança valem na Unidade do canal: módulo, função Chat ligada nela e exceções do perfil
        ou da pessoa. Parte das permissões do PERFIL: uma concessão feita só em outra Unidade não vaza para esta."""
        from ..services import acesso_cache, acesso_decisao

        if not self._chat_funcao_ligada(unidade):
            return False
        base = acesso_cache.permissoes_atuais(user.perfil)
        return acesso_decisao.decidir(
            user.permissions if base is None else base, chave, unidade=unidade, perfil=user.perfil, id_usuario=user.id_usuario,
        ).pode

    def _chat_pode_editar_proprio(self, user, canal: dict) -> bool:
        chave = r.PERMISSAO_CANAIS_PROPRIOS
        return (user.has_permission(chave) and r.criou_o_canal(user.id_usuario, canal)
                and self._chat_pode_na_unidade(user, chave, canal["unidade"]))

    def _chat_exigir_lideranca(self, user, *chaves: str) -> None:
        """Quem não administra precisa usar o Chat e ter ao menos uma das chaves pedidas."""
        self._chat_exigir_permissao(user)
        if not user.has_any_permission(*chaves):
            raise _http(status.HTTP_403_FORBIDDEN, ACCESS_DENIED_MESSAGE)

    def _chat_exigir_na_unidade(self, user, chave: str, unidade: str) -> None:
        if not self._chat_funcao_ligada(unidade):
            raise _http(status.HTTP_403_FORBIDDEN, "O Chat está desligado nesta Unidade.")
        if not self._chat_pode_na_unidade(user, chave, unidade):
            raise _http(status.HTTP_403_FORBIDDEN, ACCESS_DENIED_MESSAGE)

    def _chat_exigir_criador_ve(self, cursor, user, cfg: dict) -> None:
        """Sem administrar, ninguém cria nem deixa um canal que ele mesmo não enxerga (ficaria sem como cuidar dele)."""
        if cfg["quem_ve"] is None:
            return
        quem = self._chat_quem(cursor, user)
        virtual = {"quem_ve": r.json_perfis(cfg["quem_ve"]), "acesso": {"ve": {"pessoas": cfg["ve_pessoas"], "equipes": cfg["ve_equipes"]}}}
        if not r.ve_o_canal(user.perfil, virtual, quem):
            raise _http(status.HTTP_422_UNPROCESSABLE_CONTENT, "Inclua você (pessoa, cargo ou equipe) em \"Quem vê o canal\".")

    def _chat_canal_gerivel(self, cursor, user, id_canal: int) -> dict:
        """Canal que a pessoa pode editar ou arquivar: com administrar, qualquer um do escopo; senão, só o que ela criou e
        ainda enxerga (se quem administra a tirou de "Quem vê", ser o criador não devolve o acesso)."""
        canal = self._chat_canal_admin(cursor, user, id_canal)
        if user.has_permission(r.PERMISSAO_ADMINISTRAR):
            return canal
        if not r.ve_o_canal(user.perfil, canal, self._chat_quem(cursor, user)):
            raise _http(status.HTTP_404_NOT_FOUND, "Canal não encontrado.")
        if not r.criou_o_canal(user.id_usuario, canal):
            raise _http(status.HTTP_403_FORBIDDEN, ACCESS_DENIED_MESSAGE)
        self._chat_exigir_na_unidade(user, r.PERMISSAO_CANAIS_PROPRIOS, canal["unidade"])
        return canal

    def _chat_canal_admin(self, cursor, user, id_canal: int) -> dict:
        cursor.execute(f"SELECT {_COLUNAS_CANAL} FROM dbo.chat_canais WHERE id_canal = ? AND tipo <> 'direta'", (int(id_canal),))
        linhas = rows_to_dicts(cursor, cursor.fetchall())
        if not linhas:
            raise _http(status.HTTP_404_NOT_FOUND, "Canal não encontrado.")
        canal = linhas[0]
        canal["unidade"], canal["unidade_nome"] = self._chat_unidade_admin(cursor, user, normalize_text(canal["unidade"]))
        self._chat_anexar_acesso(cursor, [canal])
        return canal

    def _chat_validar(self, cursor, dados: dict, *, padrao: bool = False) -> dict:
        try:
            return r.validar_canal(dados, perfis_validos=self._chat_nomes_perfis(cursor), padrao=padrao)
        except r.ConfigInvalida as exc:
            raise _http(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc

    @staticmethod
    def _chat_nome_livre(cursor, unidade: str, nome: str, id_canal: int | None = None) -> None:
        cursor.execute(
            "SELECT id_canal FROM dbo.chat_canais WHERE unidade = ? AND nome = ? AND id_canal <> ?",
            (unidade, nome, int(id_canal or 0)),
        )
        if cursor.fetchone():
            raise _http(status.HTTP_409_CONFLICT, "Já existe um canal com este nome nesta Unidade (talvez arquivado).")

    @staticmethod
    def _chat_pessoas_por_perfil(cursor, unidade: str) -> dict[str, int]:
        """{perfil: pessoas ativas vinculadas à Unidade} — a tela de configurar faz o resumo "N veem, M enviam" com isto."""
        cursor.execute(
            "SELECT u.perfil_id, COUNT(DISTINCT uo.id_usuario) FROM dbo.usuarios_operacoes uo "
            "JOIN dbo.usuarios u ON u.id_usuario = uo.id_usuario WHERE uo.operacao = ? AND u.status = 'Ativo' GROUP BY u.perfil_id",
            (unidade,),
        )
        return {normalize_text(p): int(n) for p, n in cursor.fetchall() if normalize_text(p)}

    @staticmethod
    def _chat_icones(cursor, unidades: list[str]) -> dict[str, str]:
        """Ícone do topo escolhido por Unidade (sem linha ou sem valor = padrão; valor fora da lista também volta ao padrão)."""
        if not unidades:
            return {}
        marcadores = ",".join("?" for _ in unidades)
        cursor.execute(f"SELECT unidade, icone FROM dbo.chat_unidade_config WHERE icone IS NOT NULL AND unidade IN ({marcadores})", tuple(unidades))
        return {normalize_text(u): i for u, i in cursor.fetchall() if i in r.ICONES_CHAT}

    def chat_admin_definir_icone(self, user, unidade: str, icone: str) -> dict:
        self._chat_exigir_admin(user)
        try:
            icone = r.icone_chat_valido(icone)
        except r.ConfigInvalida as exc:
            raise _http(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
        conn, cursor = self._chat_abrir()
        try:
            chave, nome = self._chat_unidade_admin(cursor, user, unidade)
            anterior = self._chat_icones(cursor, [chave]).get(chave, r.ICONE_CHAT_PADRAO)
            cursor.execute(
                "UPDATE dbo.chat_unidade_config SET icone = ?, atualizado_por = ?, atualizado_em = SYSUTCDATETIME() WHERE unidade = ?; "
                "IF @@ROWCOUNT = 0 INSERT INTO dbo.chat_unidade_config (unidade, icone, atualizado_por) VALUES (?, ?, ?);",
                (icone, user.username[:180], chave, chave, icone, user.username[:180]),
            )
            conn.commit()
            return {"unidade": chave, "unidade_nome": nome, "icone": icone, "icone_anterior": anterior}
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def chat_admin_unidades(self, user) -> dict:
        """Unidades que esta pessoa pode configurar, com o estado da função Chat em cada uma. Sem administrar: só as
        Unidades onde pode criar (ou, sem criar, cuidar dos próprios), e só chave e nome."""
        admin = user.has_permission(r.PERMISSAO_ADMINISTRAR)
        if not admin:
            self._chat_exigir_lideranca(user, r.PERMISSAO_CRIAR_CANAL, r.PERMISSAO_CANAIS_PROPRIOS)
        conn, cursor = self._chat_abrir()
        try:
            unidades = self._chat_unidades(cursor, user)
            if not admin:
                chave = r.PERMISSAO_CRIAR_CANAL if user.has_permission(r.PERMISSAO_CRIAR_CANAL) else r.PERMISSAO_CANAIS_PROPRIOS
                return {"unidades": [{"chave": u, "nome": n, "chat_ligado": True} for u, n in unidades.items()
                                     if self._chat_pode_na_unidade(user, chave, u)]}
            regras = self._chat_regras_dm(cursor, list(unidades)) if hasattr(self, "_chat_regras_dm") else {}
            icones = self._chat_icones(cursor, list(unidades))
            def habilitados(u: str) -> dict:
                h = self._chat_habilitados_dm(cursor, u)
                return {"dm_pessoas": sorted(h["pessoas"]), "dm_perfis": sorted(h["perfis"])}

            return {"unidades": [{"chave": u, "nome": n, "chat_ligado": self._chat_funcao_ligada(u),
                                  "regra_dm": r.regra_dm_valida(regras.get(u, r.REGRA_DM_PADRAO)), "icone": icones.get(u, r.ICONE_CHAT_PADRAO),
                                  **habilitados(u)}
                                 for u, n in unidades.items()]}
        finally:
            conn.close()

    def chat_admin_canais(self, user, unidade: str) -> dict:
        """Todos os canais da Unidade, arquivados inclusive, e os perfis que podem ser escolhidos. Sem administrar:
        só os canais que a própria pessoa criou (os perfis servem à janela de canal)."""
        admin = user.has_permission(r.PERMISSAO_ADMINISTRAR)
        if not admin:
            self._chat_exigir_lideranca(user, r.PERMISSAO_CRIAR_CANAL, r.PERMISSAO_CANAIS_PROPRIOS)
        conn, cursor = self._chat_abrir()
        try:
            chave, nome_unidade = self._chat_unidade_admin(cursor, user, unidade)
            if not admin and not any(user.has_permission(p) and self._chat_pode_na_unidade(user, p, chave)
                                     for p in (r.PERMISSAO_CRIAR_CANAL, r.PERMISSAO_CANAIS_PROPRIOS)):
                raise _http(status.HTTP_403_FORBIDDEN, ACCESS_DENIED_MESSAGE)
            self._chat_semear_geral(cursor)
            nomes = self._chat_nomes_perfis(cursor)
            cursor.execute(f"SELECT {_COLUNAS_CANAL} FROM dbo.chat_canais WHERE unidade = ? AND tipo <> 'direta' ORDER BY padrao DESC, nome", (chave,))
            canais = rows_to_dicts(cursor, cursor.fetchall())
            quem = self._chat_quem_de(cursor, user, canais)
            if not admin:
                canais = [c for c in canais if r.criou_o_canal(user.id_usuario, c) and r.ve_o_canal(user.perfil, c, quem)]
            for c in canais:
                c["unidade"], c["unidade_nome"] = chave, nome_unidade
            roster = self._chat_roster(cursor, [chave])[chave]
            por_perfil = self._chat_pessoas_por_perfil(cursor, chave)
            usados = {p for c in canais for papel in ("quem_ve", "quem_envia") for p in (r.perfis_que_enviam(c.get(papel)) or ())}
            # Cargos que dá para escolher: só os que existem nesta operação (+ Administrador) e os que já estão em uso num canal.
            cargos = {i for i in nomes if i in por_perfil or i == r.ROLE_ADMIN or i in usados}
            return {
                "pessoas": [{"id": p["id"], "nome": p["nome"], "cargo": p["cargo"], "perfil": p["perfil"], "equipe": p["equipe"], "equipe_nome": p["equipe_nome"]}
                            for p in roster],
                "equipes": [{**e, "pessoas": sum(1 for p in roster if p["equipe"] == e["id"])} for e in self._chat_equipes_da_unidade(cursor, chave)],
                "unidade": chave,
                "unidade_nome": nome_unidade,
                "chat_ligado": self._chat_funcao_ligada(chave),
                "perfis": [{"id": i, "nome": n} for i, n in sorted(nomes.items(), key=lambda x: x[1]) if i in cargos],
                "pessoas_por_perfil": self._chat_pessoas_por_perfil(cursor, chave),
                "canais": [self._chat_canal_saida(c, nomes) for c in canais],
            }
        finally:
            conn.close()

    def chat_admin_criar(self, user, unidade: str, dados: dict) -> dict:
        admin = user.has_permission(r.PERMISSAO_ADMINISTRAR)
        if not admin:
            self._chat_exigir_lideranca(user, r.PERMISSAO_CRIAR_CANAL)
        conn, cursor = self._chat_abrir()
        try:
            chave, _nome_unidade = self._chat_unidade_admin(cursor, user, unidade)
            if not admin:
                self._chat_exigir_na_unidade(user, r.PERMISSAO_CRIAR_CANAL, chave)
            cfg = self._chat_validar(cursor, dados)
            self._chat_conferir_acesso(cursor, chave, cfg)
            if not admin:
                self._chat_exigir_criador_ve(cursor, user, cfg)
            self._chat_nome_livre(cursor, chave, cfg["nome"])
            cursor.execute(
                "INSERT INTO dbo.chat_canais (unidade, nome, tipo, quem_envia, quem_ve, permite_anexos, padrao, ativo, criado_por, criado_por_id) "
                "OUTPUT INSERTED.id_canal VALUES (?, ?, ?, ?, ?, ?, 0, 1, ?, ?)",
                (chave, cfg["nome"], cfg["tipo"], r.json_perfis(cfg["quem_envia"]), r.json_perfis(cfg["quem_ve"]),
                 int(cfg["permite_anexos"]), user.username[:180], user.id_usuario or None),
            )
            novo = int(cursor.fetchone()[0])
            self._chat_gravar_acesso(cursor, novo, cfg, user.username)
            conn.commit()
            return self._chat_canal_saida(self._chat_canal_admin(cursor, user, novo), self._chat_nomes_perfis(cursor))
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def chat_admin_editar(self, user, id_canal: int, dados: dict) -> tuple[dict, dict]:
        """Devolve (antes, depois) para a auditoria. O Geral não muda de configuração. A Unidade do canal nunca muda."""
        admin = user.has_permission(r.PERMISSAO_ADMINISTRAR)
        if not admin:
            self._chat_exigir_lideranca(user, r.PERMISSAO_CANAIS_PROPRIOS)
        conn, cursor = self._chat_abrir()
        try:
            canal = self._chat_canal_gerivel(cursor, user, id_canal)
            nomes = self._chat_nomes_perfis(cursor)
            antes = self._chat_canal_saida(canal, nomes)
            cfg = self._chat_validar(cursor, dados, padrao=bool(canal.get("padrao")))
            self._chat_conferir_acesso(cursor, canal["unidade"], cfg)
            if not admin:
                self._chat_exigir_criador_ve(cursor, user, cfg)
            self._chat_nome_livre(cursor, canal["unidade"], cfg["nome"], int(canal["id_canal"]))
            cursor.execute(
                "UPDATE dbo.chat_canais SET nome = ?, tipo = ?, quem_envia = ?, quem_ve = ?, permite_anexos = ?, "
                "atualizado_em = SYSUTCDATETIME(), atualizado_por = ? WHERE id_canal = ?",
                (cfg["nome"], cfg["tipo"], r.json_perfis(cfg["quem_envia"]), r.json_perfis(cfg["quem_ve"]),
                 int(cfg["permite_anexos"]), user.username[:180], int(canal["id_canal"])),
            )
            self._chat_gravar_acesso(cursor, int(canal["id_canal"]), cfg, user.username)
            conn.commit()
            return antes, self._chat_canal_saida(self._chat_canal_admin(cursor, user, id_canal), nomes)
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def chat_admin_arquivar(self, user, id_canal: int, arquivar: bool) -> dict:
        """Arquivar esconde o canal da conversa sem apagar mensagens; desarquivar traz de volta. O Geral não arquiva.
        Quem não administra só arquiva o que criou; desarquivar continua com quem administra."""
        if not user.has_permission(r.PERMISSAO_ADMINISTRAR):
            if not arquivar:
                raise _http(status.HTTP_403_FORBIDDEN, ACCESS_DENIED_MESSAGE)
            self._chat_exigir_lideranca(user, r.PERMISSAO_CANAIS_PROPRIOS)
        conn, cursor = self._chat_abrir()
        try:
            canal = self._chat_canal_gerivel(cursor, user, id_canal)
            if canal.get("padrao") and arquivar:
                raise _http(status.HTTP_409_CONFLICT, "O canal Geral é de todos da Unidade e não pode ser arquivado.")
            if arquivar:
                cursor.execute(
                    "UPDATE dbo.chat_canais SET ativo = 0, arquivado_em = SYSUTCDATETIME(), arquivado_por = ?, "
                    "atualizado_em = SYSUTCDATETIME(), atualizado_por = ? WHERE id_canal = ?",
                    (user.username[:180], user.username[:180], int(canal["id_canal"])),
                )
            else:
                cursor.execute(
                    "UPDATE dbo.chat_canais SET ativo = 1, arquivado_em = NULL, arquivado_por = NULL, "
                    "atualizado_em = SYSUTCDATETIME(), atualizado_por = ? WHERE id_canal = ?",
                    (user.username[:180], int(canal["id_canal"])),
                )
            conn.commit()
            return self._chat_canal_saida(self._chat_canal_admin(cursor, user, id_canal), self._chat_nomes_perfis(cursor))
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()


def analisar_anexo(id_anexo: int) -> dict | None:
    """Tarefa de fundo (task_queue): função de módulo, sem estado, para poder ir para o RQ quando houver Redis."""
    from ..config import get_settings
    from .db_repository import DatabaseRepository

    return DatabaseRepository(get_settings()).chat_anexo_analisar(id_anexo)

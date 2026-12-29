"""Chat interno, Etapa 4 (13/nov/2026): conversa direta (DM) entre 2 pessoas da MESMA Unidade. Schema em chat_schema_v075.py.

Regras (todas no servidor):
  * as 2 pessoas estão vinculadas à Unidade (`usuarios_operacoes`) e ativas; a função Chat está ligada na Unidade;
  * a regra de DM da Unidade (`chat_unidade_config.regra_dm`; sem linha = so_supervisor) permite o par
    (services/chat_regras.dm_permitida). O vínculo supervisor -> operador vem de `dbo.usuarios_supervisores`, o mesmo de
    Equipes, WFM e Monitoria;
  * só as 2 pessoas leem a DM e recebem pelo tempo real; ninguém mais, nem quem tem chat.administrar;
  * a regra vale também para DM já aberta: se a Unidade desligar o Chat ou a DM, ou o par deixar de ser permitido, a DM some
    (as mensagens continuam guardadas).
Mensagens, leitura, edição, resposta e anexos são os mesmos dos canais (a DM é um chat_canais tipo 'direta').
"""

from __future__ import annotations

import json

from fastapi import HTTPException, status

from ..services import chat_regras as r
from ..services.helpers import normalize_text


def _http(codigo: int, detalhe: str) -> HTTPException:
    return HTTPException(status_code=codigo, detail=detalhe)


def _nome(linha: dict) -> str:
    return " ".join(p for p in (normalize_text(linha.get("nome")), normalize_text(linha.get("sobrenome"))) if p) or normalize_text(linha.get("login"))


class ChatDiretasRepositoryMixin:
    # ------------------------------------------------------------------ escopo da DM
    @staticmethod
    def _chat_regras_dm(cursor, unidades: list[str]) -> dict[str, str]:
        if not unidades:
            return {}
        marcadores = ",".join("?" for _ in unidades)
        cursor.execute(f"SELECT unidade, regra_dm FROM dbo.chat_unidade_config WHERE unidade IN ({marcadores})", tuple(unidades))
        salvas = {normalize_text(u): normalize_text(g) for u, g in cursor.fetchall()}
        return {u: salvas.get(u, r.REGRA_DM_PADRAO) for u in unidades}

    @staticmethod
    def _chat_habilitados_dm(cursor, unidade: str) -> dict[str, set]:
        """Pessoas e cargos escolhidos na regra "Pessoas específicas" da Unidade (vazio = ninguém além do vínculo com o supervisor)."""
        cursor.execute("SELECT unidade, dm_pessoas, dm_perfis FROM dbo.chat_unidade_config WHERE unidade IN (?)", (unidade,))
        linha = next(iter(cursor.fetchall()), None)
        if not linha:
            return {"pessoas": set(), "perfis": set()}

        def lista(bruto) -> list:
            try:
                valor = json.loads(bruto) if bruto else []
            except (TypeError, ValueError):
                return []  # JSON quebrado falha fechado: ninguém a mais
            return valor if isinstance(valor, list) else []

        return {"pessoas": {int(i) for i in lista(linha[1]) if str(i).lstrip("-").isdigit()},
                "perfis": {str(p) for p in lista(linha[2])}}

    def _chat_unidades_dm(self, cursor, user, operacao: str | None = None) -> dict[str, tuple[str, str]]:
        """{unidade: (nome, regra)} onde a pessoa pode ter DM: vinculada, Unidade ativa, Chat ligado e regra != desligada.
        DM exige vínculo mesmo para Administrador/Gestor (é sempre entre 2 pessoas da MESMA Unidade)."""
        if not user.has_permission(r.PERMISSAO_USAR) or not getattr(user, "id_usuario", None):
            return {}
        cursor.execute(
            "SELECT o.chave, o.nome FROM dbo.usuarios_operacoes uo JOIN dbo.operacoes o ON o.chave = uo.operacao "
            "WHERE uo.id_usuario = ? AND o.ativo = 1 ORDER BY o.nome",
            (int(user.id_usuario),),
        )
        minhas = {normalize_text(c): normalize_text(n) or normalize_text(c) for c, n in cursor.fetchall() if normalize_text(c)}
        ativa = self._chat_unidade_ativa(cursor, user, operacao)  # DM só na operação ativa
        minhas = {u: n for u, n in minhas.items() if u in ativa and self._chat_funcao_ligada(u)}
        regras = self._chat_regras_dm(cursor, list(minhas))
        return {u: (n, regras[u]) for u, n in minhas.items() if regras[u] != "desligada"}

    @staticmethod
    def _chat_pessoas_unidade(cursor, unidade: str) -> dict[int, dict]:
        cursor.execute(
            "SELECT u.id_usuario, u.login, u.nome, u.sobrenome, u.cargo, u.perfil_id FROM dbo.usuarios_operacoes uo "
            "JOIN dbo.usuarios u ON u.id_usuario = uo.id_usuario WHERE uo.operacao = ? AND u.status = 'Ativo'",
            (unidade,),
        )
        pessoas = {}
        for i, login, nome, sobrenome, cargo, perfil in cursor.fetchall():
            linha = {"id": int(i), "login": normalize_text(login), "nome": normalize_text(nome), "sobrenome": normalize_text(sobrenome),
                     "cargo": normalize_text(cargo), "perfil": normalize_text(perfil)}
            linha["nome_completo"] = _nome(linha)
            pessoas[int(i)] = linha
        return pessoas

    @staticmethod
    def _chat_supervisores_de(cursor, ids: list[int]) -> dict[int, set[int]]:
        """operador -> supervisores (dbo.usuarios_supervisores), só entre as pessoas informadas."""
        if not ids:
            return {}
        marcadores = ",".join("?" for _ in ids)
        cursor.execute(
            f"SELECT id_operador, id_supervisor FROM dbo.usuarios_supervisores WHERE id_operador IN ({marcadores}) OR id_supervisor IN ({marcadores})",
            (*ids, *ids),
        )
        mapa: dict[int, set[int]] = {}
        for operador, supervisor in cursor.fetchall():
            mapa.setdefault(int(operador), set()).add(int(supervisor))
        return mapa

    def _chat_permitidos_na_unidade(self, cursor, user, unidade: str, regra: str) -> dict[int, dict]:
        pessoas = self._chat_pessoas_unidade(cursor, unidade)
        eu = pessoas.get(int(user.id_usuario))
        if not eu:
            return {}
        supervisores = self._chat_supervisores_de(cursor, list(pessoas)) if regra != "livre" else {}
        habilitados = self._chat_habilitados_dm(cursor, unidade) if regra == "especificas" else None
        return {i: p for i, p in pessoas.items() if r.dm_permitida(regra, eu, p, supervisores, habilitados)}

    # ------------------------------------------------------------------ pessoas e abrir
    def chat_dm_pessoas(self, user, operacao: str | None = None) -> dict:
        """Com quem posso abrir conversa direta (respeitando a regra de cada Unidade)."""
        self._chat_exigir_permissao(user)
        conn, cursor = self._chat_abrir()
        try:
            vistas: dict[int, dict] = {}
            for unidade, (nome_unidade, regra) in self._chat_unidades_dm(cursor, user, operacao).items():
                for i, p in self._chat_permitidos_na_unidade(cursor, user, unidade, regra).items():
                    vistas.setdefault(i, {
                        "id": i, "nome": p["nome_completo"], "cargo": p["cargo"], "iniciais": r.iniciais(p["nome_completo"]),
                        "unidade": unidade, "unidade_nome": nome_unidade,
                    })
            avatares = self._chat_avatares_por_id(cursor, list(vistas))
            for i, p in vistas.items():
                p["avatar"] = avatares.get(i, "")
            return {"pessoas": sorted(vistas.values(), key=lambda p: p["nome"].casefold())}
        finally:
            conn.close()

    def chat_dm_abrir(self, user, id_usuario: int, unidade: str | None = None, operacao: str | None = None) -> dict:
        """Abre (ou devolve a já existente) DM com a pessoa, numa Unidade em comum onde a regra permite. 403 se não pode."""
        self._chat_exigir_permissao(user)
        conn, cursor = self._chat_abrir()
        try:
            alvo = int(id_usuario)
            candidatas = self._chat_unidades_dm(cursor, user, operacao)
            if unidade:
                candidatas = {u: v for u, v in candidatas.items() if u == normalize_text(unidade)}
            escolhida = None
            for u, (_nome_unidade, regra) in candidatas.items():
                permitidos = self._chat_permitidos_na_unidade(cursor, user, u, regra)
                if alvo in permitidos:
                    escolhida = (u, permitidos[alvo])
                    break
            if not escolhida:
                raise _http(status.HTTP_403_FORBIDDEN, "Você não pode abrir conversa direta com esta pessoa.")
            u, outro = escolhida
            nome = r.nome_dm(user.id_usuario, alvo)
            cursor.execute("SELECT id_canal FROM dbo.chat_canais WHERE unidade = ? AND nome = ? AND tipo = 'direta'", (u, nome))
            linha = cursor.fetchone()
            if linha:
                id_canal = int(linha[0])
            else:
                cursor.execute(
                    "INSERT INTO dbo.chat_canais (unidade, nome, tipo, quem_envia, ativo, criado_por) OUTPUT INSERTED.id_canal "
                    "VALUES (?, ?, 'direta', NULL, 1, ?)",
                    (u, nome, user.username[:180]),
                )
                id_canal = int(cursor.fetchone()[0])
                for i, login in ((int(user.id_usuario), user.username), (alvo, outro["login"])):
                    cursor.execute("INSERT INTO dbo.chat_canal_membros (id_canal, id_usuario, login) VALUES (?, ?, ?)", (id_canal, i, login[:180]))
                conn.commit()
            dm = self._chat_dm_do_usuario(cursor, user, id_canal, operacao)
            if not dm:
                raise _http(status.HTTP_403_FORBIDDEN, "Você não pode abrir conversa direta com esta pessoa.")
            return {**self._chat_dm_saida(dm), "logins": [user.username, outro["login"]]}
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    # ------------------------------------------------------------------ DMs visíveis
    def _chat_dms(self, cursor, user, operacao: str | None = None) -> list[dict]:
        """DMs da pessoa que continuam permitidas agora (Unidade com Chat ligado, regra e par ainda válidos)."""
        unidades = self._chat_unidades_dm(cursor, user, operacao)
        if not unidades:
            return []
        cursor.execute(
            "SELECT c.id_canal, c.unidade, c.nome, o.id_usuario FROM dbo.chat_canal_membros eu "
            "JOIN dbo.chat_canais c ON c.id_canal = eu.id_canal AND c.tipo = 'direta' AND c.ativo = 1 "
            "JOIN dbo.chat_canal_membros o ON o.id_canal = c.id_canal AND o.id_usuario <> eu.id_usuario "
            "WHERE eu.id_usuario = ?",
            (int(user.id_usuario),),
        )
        linhas = cursor.fetchall()
        permitidos_por_unidade: dict[str, dict[int, dict]] = {}
        saida = []
        for id_canal, unidade, nome, outro in linhas:
            unidade = normalize_text(unidade)
            if unidade not in unidades:
                continue
            if unidade not in permitidos_por_unidade:
                permitidos_por_unidade[unidade] = self._chat_permitidos_na_unidade(cursor, user, unidade, unidades[unidade][1])
            pessoa = permitidos_por_unidade[unidade].get(int(outro))
            if not pessoa:
                continue
            saida.append({
                "id_canal": int(id_canal), "unidade": unidade, "unidade_nome": unidades[unidade][0], "nome": normalize_text(nome),
                "tipo": "direta", "quem_envia": None, "quem_ve": None, "permite_anexos": True, "padrao": False, "ativo": True,
                "arquivado_em": None, "outro": pessoa,
            })
        return saida

    def _chat_dm_do_usuario(self, cursor, user, id_canal: int, operacao: str | None = None) -> dict | None:
        return next((d for d in self._chat_dms(cursor, user, operacao) if d["id_canal"] == int(id_canal)), None)

    @staticmethod
    def _chat_dm_saida(d: dict) -> dict:
        outro = d["outro"]
        return {
            "id": d["id_canal"], "tipo": "direta", "nome": outro["nome_completo"], "unidade": d["unidade"], "unidade_nome": d["unidade_nome"],
            "padrao": False, "quem_ve": None, "quem_envia": None, "todos_enviam": True, "permite_anexos": True, "arquivado": False,
            "pode_enviar": True, "pessoas": 2,
            "pessoa": {"id": outro["id"], "nome": outro["nome_completo"], "cargo": outro["cargo"], "iniciais": r.iniciais(outro["nome_completo"])},
        }

    # ------------------------------------------------------------------ regra de DM por Unidade (admin; tela vem depois)
    def chat_admin_definir_regra_dm(self, user, unidade: str, regra: str, pessoas: list[int] | None = None, perfis: list[str] | None = None) -> dict:
        self._chat_exigir_admin(user)
        try:
            regra = r.regra_dm_valida(regra)
            ids, chaves = r.dm_habilitados_validos(pessoas, perfis) if regra == "especificas" else ([], [])
        except r.ConfigInvalida as exc:
            raise _http(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
        conn, cursor = self._chat_abrir()
        try:
            chave, nome = self._chat_unidade_admin(cursor, user, unidade)
            if ids and not set(ids) <= set(self._chat_pessoas_unidade(cursor, chave)):
                raise _http(status.HTTP_422_UNPROCESSABLE_CONTENT, "Escolha só pessoas desta Unidade.")
            anterior = self._chat_regras_dm(cursor, [chave])[chave]
            antes = self._chat_habilitados_dm(cursor, chave)
            gravar_pessoas = json.dumps(ids) if ids else None
            gravar_perfis = json.dumps(chaves, ensure_ascii=False) if chaves else None
            cursor.execute(
                "UPDATE dbo.chat_unidade_config SET regra_dm = ?, dm_pessoas = ?, dm_perfis = ?, atualizado_por = ?, atualizado_em = SYSUTCDATETIME() WHERE unidade = ?; "
                "IF @@ROWCOUNT = 0 INSERT INTO dbo.chat_unidade_config (unidade, regra_dm, dm_pessoas, dm_perfis, atualizado_por) VALUES (?, ?, ?, ?, ?);",
                (regra, gravar_pessoas, gravar_perfis, user.username[:180], chave, chave, regra, gravar_pessoas, gravar_perfis, user.username[:180]),
            )
            conn.commit()
            return {"unidade": chave, "unidade_nome": nome, "regra_dm": regra, "regra_anterior": anterior,
                    "pessoas": ids, "perfis": chaves, "pessoas_anteriores": sorted(antes["pessoas"]), "perfis_anteriores": sorted(antes["perfis"])}
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

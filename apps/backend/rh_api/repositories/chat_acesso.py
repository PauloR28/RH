"""Chat: quem vê e quem envia por PESSOA e por EQUIPE, além dos cargos (V095, 13/dez/2026).

Vê o canal quem tem qualquer um dos três: cargo escolhido (`chat_canais.quem_ve`), pessoa escolhida ou equipe escolhida
(`chat_canal_acesso`). Tudo conferido no servidor, dentro da Unidade do canal: pessoa ou equipe de outra Unidade é recusada.
"""

from __future__ import annotations

from fastapi import status

from ..services import chat_regras as r
from ..services.helpers import normalize_text
from .chat_curtidas import _nome


def _http(codigo: int, detalhe: str):
    from .chat import _http as http

    return http(codigo, detalhe)


class ChatAcessoRepositoryMixin:
    # ------------------------------------------------------------------ leitura
    @staticmethod
    def _chat_anexar_acesso(cursor, canais: list[dict]) -> None:
        """Põe em cada canal `acesso` = {"ve": {"pessoas": {...}, "equipes": {...}}, "envia": {...}} (1 consulta para todos)."""
        for c in canais:
            c["acesso"] = {"ve": {"pessoas": set(), "equipes": set()}, "envia": {"pessoas": set(), "equipes": set()}}
        ids = [int(c["id_canal"]) for c in canais]
        if not ids:
            return
        por_id = {int(c["id_canal"]): c for c in canais}
        for i in range(0, len(ids), 500):
            lote = ids[i:i + 500]
            cursor.execute(
                "SELECT id_canal, papel, tipo, ref FROM dbo.chat_canal_acesso "  # nosec B608 - só "?" gerados aqui
                f"WHERE id_canal IN ({','.join('?' for _ in lote)})", tuple(lote),
            )
            for id_canal, papel, tipo, ref in cursor.fetchall():
                destino = por_id[int(id_canal)]["acesso"].get(normalize_text(papel))
                if destino is not None:
                    destino["pessoas" if normalize_text(tipo) == "pessoa" else "equipes"].add(int(ref))

    @staticmethod
    def _chat_tem_acesso_escolhido(canais: list[dict]) -> bool:
        return any(c["acesso"][p][t] for c in canais for p in ("ve", "envia") for t in ("pessoas", "equipes"))

    def _chat_quem(self, cursor, user) -> r.Quem:
        """Id e equipe de quem está pedindo (a equipe só é lida quando algum canal escolhe pessoas ou equipes)."""
        id_usuario = int(user.id_usuario) if getattr(user, "id_usuario", None) else None
        equipe = None
        if id_usuario is not None:
            cursor.execute("SELECT id_equipe FROM dbo.usuarios WHERE id_usuario = ?", (id_usuario,))
            linha = cursor.fetchone()
            equipe = int(linha[0]) if linha and linha[0] is not None else None
        return r.Quem(id_usuario, equipe)

    def _chat_quem_de(self, cursor, user, canais: list[dict]) -> r.Quem | None:
        """Anexa o acesso escolhido aos canais e devolve quem é a pessoa (None quando nenhum canal escolhe pessoa/equipe)."""
        self._chat_anexar_acesso(cursor, canais)
        return self._chat_quem(cursor, user) if self._chat_tem_acesso_escolhido(canais) else None

    @staticmethod
    def _chat_roster(cursor, unidades: list[str]) -> dict[str, list[dict]]:
        """Pessoas ativas de cada Unidade: {unidade: [{id, nome, perfil, cargo, equipe, equipe_nome}]}."""
        saida: dict[str, list[dict]] = {u: [] for u in unidades}
        if not unidades:
            return saida
        cursor.execute(
            "SELECT DISTINCT uo.operacao, u.id_usuario, u.nome, u.sobrenome, u.login, u.perfil_id, u.cargo, u.id_equipe, e.nome "  # nosec B608
            "FROM dbo.usuarios_operacoes uo JOIN dbo.usuarios u ON u.id_usuario = uo.id_usuario "
            "LEFT JOIN dbo.equipes_operacao e ON e.id_equipe = u.id_equipe "
            f"WHERE uo.operacao IN ({','.join('?' for _ in unidades)}) AND u.status = 'Ativo' ORDER BY u.nome, u.sobrenome",
            tuple(unidades),
        )
        for op, i, nome, sobrenome, login, perfil, cargo, id_equipe, nome_equipe in cursor.fetchall():
            saida.setdefault(normalize_text(op), []).append({
                "id": int(i), "nome": _nome(nome, sobrenome, login), "perfil": normalize_text(perfil), "cargo": normalize_text(cargo),
                "equipe": int(id_equipe) if id_equipe is not None else None, "equipe_nome": normalize_text(nome_equipe),
            })
        return saida

    @staticmethod
    def _chat_equipes_da_unidade(cursor, unidade: str) -> list[dict]:
        cursor.execute("SELECT id_equipe, nome FROM dbo.equipes_operacao WHERE operacao = ? AND ativo = 1 ORDER BY nome", (unidade,))
        return [{"id": int(i), "nome": normalize_text(n)} for i, n in cursor.fetchall()]

    @staticmethod
    def _chat_quem_ve_lista(canal: dict, roster: list[dict]) -> list[dict]:
        """As pessoas que hoje veem o canal, cada uma com `envia` e `como` entrou."""
        saida = []
        for p in roster:
            q = r.Quem(p["id"], p["equipe"])
            if not r.ve_o_canal(p["perfil"], canal, q):
                continue
            perfis = r.perfis_que_veem(canal.get("quem_ve"))
            pessoas, _equipes = r._escolhidos(canal, "ve")
            if perfis is None:
                como = "Todos da operação"
            elif p["id"] in pessoas:
                como = "Escolhida"
            elif p["perfil"] in perfis:
                como = f"Cargo {p['cargo'] or p['perfil']}"
            else:
                como = f"Equipe {p['equipe_nome'] or ''}".strip()
            saida.append({**p, "envia": r.pode_enviar(p["perfil"], {**canal, "ativo": True, "arquivado_em": None, "fechado_em": None}, q),
                          "como": como, "pode_tirar": p["id"] in pessoas})
        return saida

    # ------------------------------------------------------------------ gravação
    def _chat_conferir_acesso(self, cursor, unidade: str, cfg: dict) -> list[dict]:
        """Pessoas e equipes escolhidas têm de ser da Unidade do canal; quem envia precisa estar entre quem vê.
        Sem pessoa nem equipe escolhida (só cargos) não há o que conferir aqui."""
        if not (cfg["ve_pessoas"] or cfg["ve_equipes"] or cfg["envia_pessoas"] or cfg["envia_equipes"]):
            return []
        roster = self._chat_roster(cursor, [unidade])[unidade]
        ids_pessoas = {p["id"] for p in roster}
        ids_equipes = {e["id"] for e in self._chat_equipes_da_unidade(cursor, unidade)}
        for chave, validos, rotulo in (("ve_pessoas", ids_pessoas, "Pessoa"), ("envia_pessoas", ids_pessoas, "Pessoa"),
                                       ("ve_equipes", ids_equipes, "Equipe"), ("envia_equipes", ids_equipes, "Equipe")):
            if not cfg[chave] <= validos:
                raise _http(status.HTTP_422_UNPROCESSABLE_CONTENT, f"{rotulo} escolhida não pertence a esta operação.")
        if cfg["quem_envia"] is not None and (cfg["ve_pessoas"] or cfg["ve_equipes"] or cfg["envia_pessoas"] or cfg["envia_equipes"]):
            virtual = {"quem_ve": r.json_perfis(cfg["quem_ve"]), "quem_envia": r.json_perfis(cfg["quem_envia"]), "tipo": cfg["tipo"],
                       "acesso": {"ve": {"pessoas": cfg["ve_pessoas"], "equipes": cfg["ve_equipes"]},
                                  "envia": {"pessoas": cfg["envia_pessoas"], "equipes": cfg["envia_equipes"]}}}
            for p in roster:
                q = r.Quem(p["id"], p["equipe"])
                envia = r.perfis_que_enviam(virtual["quem_envia"])
                manda = (p["perfil"] in (envia or ())) or r._por_pessoa_ou_equipe(virtual, "envia", q)
                if manda and not r.ve_o_canal(p["perfil"], virtual, q):
                    raise _http(status.HTTP_422_UNPROCESSABLE_CONTENT, f"{p['nome']} foi escolhida para enviar, mas não vê o canal. Inclua em \"Quem vê\".")
        return roster

    @staticmethod
    def _chat_gravar_acesso(cursor, id_canal: int, cfg: dict, usuario: str) -> None:
        cursor.execute("DELETE FROM dbo.chat_canal_acesso WHERE id_canal = ?", (int(id_canal),))
        for papel, tipo, chave in (("ve", "pessoa", "ve_pessoas"), ("ve", "equipe", "ve_equipes"),
                                   ("envia", "pessoa", "envia_pessoas"), ("envia", "equipe", "envia_equipes")):
            for ref in sorted(cfg[chave]):
                cursor.execute("INSERT INTO dbo.chat_canal_acesso (id_canal, papel, tipo, ref, criado_por) VALUES (?, ?, ?, ?, ?)",
                               (int(id_canal), papel, tipo, int(ref), usuario[:180]))

    # ------------------------------------------------------------------ "Pessoas do canal"
    def chat_admin_pessoas_do_canal(self, user, id_canal: int) -> dict:
        """Quem vê o canal agora e como entrou (cargo, equipe ou escolhida). Só quem pode gerir o canal."""
        conn, cursor = self._chat_abrir()
        try:
            canal = self._chat_canal_gerivel(cursor, user, id_canal)
            self._chat_anexar_acesso(cursor, [canal])
            roster = self._chat_roster(cursor, [canal["unidade"]])[canal["unidade"]]
            return {"id": int(canal["id_canal"]), "nome": normalize_text(canal["nome"]), "pessoas": self._chat_quem_ve_lista(canal, roster)}
        finally:
            conn.close()

    def chat_admin_tirar_pessoa(self, user, id_canal: int, id_usuario: int) -> tuple[dict, dict]:
        """Tira uma pessoa ESCOLHIDA pelo nome (o canal some para ela). Quem entra por cargo ou equipe sai mudando o cargo/equipe."""
        conn, cursor = self._chat_abrir()
        try:
            canal = self._chat_canal_gerivel(cursor, user, id_canal)
            self._chat_anexar_acesso(cursor, [canal])
            if int(id_usuario) not in r._escolhidos(canal, "ve")[0] | r._escolhidos(canal, "envia")[0]:
                raise _http(status.HTTP_409_CONFLICT, "Esta pessoa entra pelo cargo ou pela equipe. Para tirá-la, mude o cargo ou a equipe do canal.")
            if not user.has_permission(r.PERMISSAO_ADMINISTRAR) and int(id_usuario) == int(user.id_usuario or 0):
                raise _http(status.HTTP_422_UNPROCESSABLE_CONTENT, "Você não pode se tirar de um canal que gerencia.")
            cursor.execute("DELETE FROM dbo.chat_canal_acesso WHERE id_canal = ? AND tipo = 'pessoa' AND ref = ?", (int(canal["id_canal"]), int(id_usuario)))
            conn.commit()
            antes = {"id_canal": int(canal["id_canal"]), "id_usuario": int(id_usuario)}
            return antes, {"removida": True}
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

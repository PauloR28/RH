"""SQL da prova por módulo e da chamada por módulo. As regras ficam em services/treinamento_chamada.py."""

from __future__ import annotations

import json

from .base import rows_to_dicts

_ABERTAS = ("em_andamento", "pendente_chamada")


class TreinamentoChamadaMixin:
    # ------------------------------------------------------------- prova
    def _gravar_prova(self, cursor, id_trilha: int, id_item: int, titulo: str, prova: dict | None, *, actor: str = "") -> None:
        """None = quem grava não informou (mantém). Versão é imutável: mudou, nasce outra; sem prova, só desativa."""
        if prova is None:
            return
        cursor.execute(
            "SELECT id_prova, nota_minima, tempo_minutos, questoes_json FROM treinamentos_provas WHERE trilha_item_id = ? AND ativa = 1",
            (int(id_item),),
        )
        atual = cursor.fetchone()
        if prova.get("tem"):
            nota, tempo = round(float(prova["nota_minima"]), 2), int(prova["tempo_minutos"])
            questoes = json.dumps(prova["questoes"], ensure_ascii=False, sort_keys=True)
            if atual and float(atual[1]) == nota and int(atual[2]) == tempo and atual[3] == questoes:
                return
        if atual:
            cursor.execute("UPDATE treinamentos_provas SET ativa = 0 WHERE trilha_item_id = ?", (int(id_item),))
        if not prova.get("tem"):
            return
        cursor.execute("SELECT COALESCE(MAX(versao), 0) FROM treinamentos_provas WHERE trilha_item_id = ?", (int(id_item),))
        versao = int((cursor.fetchone() or [0])[0] or 0) + 1
        cursor.execute(
            """
            INSERT INTO treinamentos_provas
            (trilha_id, trilha_item_id, versao, modulo_titulo, nota_minima, tempo_minutos, questoes_json, ativa, criado_por)
            VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)
            """,
            (int(id_trilha), int(id_item), versao, titulo, nota, tempo, questoes, actor),
        )

    def provas_ativas(self, id_trilha: int) -> dict[int, dict]:
        """COM gabarito: só chamar depois de `treinamento_acesso.ve_gabarito`."""
        conn = self._connect()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT trilha_item_id, versao, nota_minima, tempo_minutos, questoes_json FROM treinamentos_provas WHERE trilha_id = ? AND ativa = 1",
                (int(id_trilha),),
            )
            return {
                int(linha["trilha_item_id"]): {
                    "tem": True,
                    "versao": int(linha["versao"]),
                    "nota_minima": float(linha["nota_minima"]),
                    "tempo_minutos": int(linha["tempo_minutos"]),
                    "questoes": json.loads(linha["questoes_json"]),
                }
                for linha in rows_to_dicts(cursor, cursor.fetchall())
            }
        finally:
            conn.close()

    def id_prova_ativa(self, id_item: int) -> int | None:
        conn = self._connect()
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT id_prova FROM treinamentos_provas WHERE trilha_item_id = ? AND ativa = 1", (int(id_item),))
            linha = cursor.fetchone()
            return int(linha[0]) if linha else None
        finally:
            conn.close()

    # ------------------------------------------------------------- chamada
    def atribuicoes_para_chamada(self, id_trilha: int) -> list[dict]:
        conn = self._connect()
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT oc.id_onboarding, oc.id_usuario, oc.id_registro, oc.status, oc.data_prevista, oc.local, oc.ministrante,
                       COALESCE(cp.nome_candidato, u.nome) AS nome,
                       CASE WHEN EXISTS (SELECT 1 FROM treinamentos_chamadas c WHERE c.onboarding_id = oc.id_onboarding)
                            THEN 1 ELSE 0 END AS tem_chamada
                FROM onboarding_candidatos oc
                LEFT JOIN candidatos_processos cp ON cp.id_registro = oc.id_registro
                LEFT JOIN usuarios u ON u.id_usuario = oc.id_usuario
                WHERE oc.trilha_id = ?
                ORDER BY nome, oc.id_onboarding
                """,
                (int(id_trilha),),
            )
            return rows_to_dicts(cursor, cursor.fetchall())
        finally:
            conn.close()

    def chamada_do_modulo(self, id_item: int) -> dict[int, dict]:
        conn = self._connect()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT onboarding_id, data_modulo, presente, prova_id FROM treinamentos_chamadas WHERE trilha_item_id = ?",
                (int(id_item),),
            )
            return {int(linha["onboarding_id"]): linha for linha in rows_to_dicts(cursor, cursor.fetchall())}
        finally:
            conn.close()

    def salvar_chamada_modulo(self, id_trilha: int, id_item: int, titulo: str, data_modulo, linhas: list[dict], *, actor: str = "") -> list[int]:
        """Grava a chamada e encerra as atribuições que já têm todos os módulos. Devolve as encerradas."""
        conn = self._connect()
        try:
            cursor = conn.cursor()
            encerradas: list[int] = []
            for linha in linhas:
                id_onboarding = int(linha["id_onboarding"])
                presente, prova_id = int(linha["presente"]), linha.get("prova_id")
                autor_liberacao = actor if prova_id else None
                # COALESCE: liberação nunca é desfeita; o CHECK da tabela barra "ausente com prova" em gravação concorrente.
                cursor.execute(
                    """
                    UPDATE treinamentos_chamadas
                    SET data_modulo = ?, presente = ?, registrado_por = ?, atualizado_em = GETDATE(),
                        liberada_em = CASE WHEN prova_id IS NULL AND ? = 1 THEN GETDATE() ELSE liberada_em END,
                        liberada_por = COALESCE(liberada_por, ?),
                        prova_id = COALESCE(prova_id, ?)
                    WHERE trilha_item_id = ? AND onboarding_id = ?
                    """,
                    (data_modulo, presente, actor, 1 if prova_id else 0, autor_liberacao, prova_id, int(id_item), id_onboarding),
                )
                if not cursor.rowcount:
                    cursor.execute(
                        """
                        INSERT INTO treinamentos_chamadas
                        (trilha_item_id, onboarding_id, trilha_id, id_usuario, id_registro, modulo_titulo, data_modulo,
                         presente, prova_id, liberada_em, liberada_por, registrado_por)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, CASE WHEN ? = 1 THEN GETDATE() END, ?, ?)
                        """,
                        (
                            int(id_item), id_onboarding, int(id_trilha), linha.get("id_usuario"), linha.get("id_registro"),
                            titulo, data_modulo, presente, prova_id, 1 if prova_id else 0, autor_liberacao, actor,
                        ),
                    )
                cursor.execute(
                    """
                    SELECT COUNT(*), COUNT(c.onboarding_id), SUM(CASE WHEN c.presente = 1 THEN 1 ELSE 0 END)
                    FROM trilhas_onboarding_itens i
                    LEFT JOIN treinamentos_chamadas c ON c.trilha_item_id = i.id_item AND c.onboarding_id = ?
                    WHERE i.trilha_id = ?
                    """,
                    (id_onboarding, int(id_trilha)),
                )
                modulos, com_chamada, presencas = (int(valor or 0) for valor in cursor.fetchone())
                if modulos and com_chamada == modulos:
                    cursor.execute(
                        "UPDATE onboarding_candidatos SET status = 'aplicado', presenca = ? WHERE id_onboarding = ? AND status IN (?, ?)",
                        ("presente" if presencas == modulos else "falta", id_onboarding, *_ABERTAS),
                    )
                    if cursor.rowcount:
                        encerradas.append(id_onboarding)
            conn.commit()
            return encerradas
        finally:
            conn.close()

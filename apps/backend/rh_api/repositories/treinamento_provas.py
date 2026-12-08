"""SQL das provas feitas (V093). Prazo, correção, tentativas e escopo ficam em services/treinamento_provas.py."""

from __future__ import annotations

from .base import rows_to_dicts


class TreinamentoProvasMixin:
    def linhas_provas(self, *, id_usuario: int | None = None, id_item: int | None = None) -> list[dict]:
        """Uma linha por módulo/participante com chamada, com `tentativas` {1, 2} e `segunda`. Traz o gabarito:
        nunca devolver estas linhas direto na API."""
        filtros, params = ["1 = 1"], []
        if id_usuario is not None:
            filtros.append("c.id_usuario = ?")
            params.append(int(id_usuario))
        if id_item is not None:
            filtros.append("c.trilha_item_id = ?")
            params.append(int(id_item))
        onde = " AND ".join(filtros)
        conn = self._connect()
        try:
            cursor = conn.cursor()
            cursor.execute(
                f"""
                SELECT c.trilha_item_id, c.onboarding_id, c.trilha_id, c.id_usuario, c.id_registro, c.modulo_titulo,
                       c.data_modulo, c.presente, c.prova_id, t.nome AS treinamento, t.id_operacao,
                       COALESCE(cp.nome_candidato, u.nome) AS nome, p.nota_minima, p.tempo_minutos, p.questoes_json,
                       CASE WHEN oc.id_onboarding IS NULL THEN 0 ELSE 1 END AS atribuido
                FROM treinamentos_chamadas c
                LEFT JOIN onboarding_candidatos oc ON oc.id_onboarding = c.onboarding_id
                LEFT JOIN trilhas_onboarding t ON t.id_trilha = c.trilha_id
                LEFT JOIN candidatos_processos cp ON cp.id_registro = c.id_registro
                LEFT JOIN usuarios u ON u.id_usuario = c.id_usuario
                LEFT JOIN treinamentos_provas p ON p.id_prova = c.prova_id
                WHERE {onde}
                ORDER BY c.data_modulo DESC, c.trilha_id, c.trilha_item_id, nome
                """,  # nosec B608 - filtros fixos; valores por parâmetro
                params,
            )
            linhas = rows_to_dicts(cursor, cursor.fetchall())
            juncao = f"JOIN treinamentos_chamadas c ON c.trilha_item_id = x.trilha_item_id AND c.onboarding_id = x.onboarding_id WHERE {onde}"
            cursor.execute(f"SELECT x.* FROM treinamentos_tentativas x {juncao}", params)  # nosec B608
            tentativas = rows_to_dicts(cursor, cursor.fetchall())
            cursor.execute(f"SELECT x.* FROM treinamentos_segundas x {juncao}", params)  # nosec B608
            segundas = rows_to_dicts(cursor, cursor.fetchall())
        finally:
            conn.close()
        por_chave: dict[tuple, dict] = {}
        for linha in linhas:
            linha["tentativas"], linha["segunda"] = {}, None
            por_chave[(int(linha["trilha_item_id"]), int(linha["onboarding_id"]))] = linha
        for t in tentativas:
            por_chave[(int(t["trilha_item_id"]), int(t["onboarding_id"]))]["tentativas"][int(t["numero"])] = t
        for s in segundas:
            por_chave[(int(s["trilha_item_id"]), int(s["onboarding_id"]))]["segunda"] = s
        return linhas

    def agora_banco(self):
        """Relógio único de prazo e agendamento."""
        conn = self._connect()
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT GETDATE()")
            return cursor.fetchone()[0]
        finally:
            conn.close()

    def criar_tentativa(self, id_item: int, id_onboarding: int, numero: int, id_usuario: int, prova_id: int, minutos: int) -> int | None:
        """None = já existia (a chave única decide entre dois pedidos simultâneos)."""
        conn = self._connect()
        try:
            cursor = conn.cursor()
            try:
                cursor.execute(
                    """
                    INSERT INTO treinamentos_tentativas
                    (trilha_item_id, onboarding_id, numero, id_usuario, prova_id, iniciada_em, prazo_em)
                    OUTPUT INSERTED.id_tentativa
                    VALUES (?, ?, ?, ?, ?, GETDATE(), DATEADD(MINUTE, ?, GETDATE()))
                    """,
                    (int(id_item), int(id_onboarding), int(numero), int(id_usuario), int(prova_id), int(minutos)),
                )
                id_tentativa = int(cursor.fetchone()[0])
            except Exception as erro:
                if type(erro).__name__ != "IntegrityError":
                    raise
                return None
            conn.commit()
            return id_tentativa
        finally:
            conn.close()

    def salvar_rascunho(self, id_tentativa: int, id_usuario: int, respostas_json: str, tolerancia: int) -> bool:
        conn = self._connect()
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                UPDATE treinamentos_tentativas SET respostas_json = ?
                WHERE id_tentativa = ? AND id_usuario = ? AND enviada_em IS NULL AND prazo_em >= DATEADD(SECOND, ?, GETDATE())
                  AND EXISTS (SELECT 1 FROM onboarding_candidatos oc WHERE oc.id_onboarding = treinamentos_tentativas.onboarding_id)
                """,
                (respostas_json, int(id_tentativa), int(id_usuario), -int(tolerancia)),
            )
            gravou = bool(cursor.rowcount)
            conn.commit()
            return gravou
        finally:
            conn.close()

    def finalizar_tentativa(self, id_tentativa: int, respostas_json: str, pontos: float, total: float, nota: float, motivo: str) -> bool:
        """Só a primeira finalização vale."""
        conn = self._connect()
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                UPDATE treinamentos_tentativas
                SET respostas_json = ?, pontos = ?, total = ?, nota = ?, motivo = ?, enviada_em = GETDATE()
                WHERE id_tentativa = ? AND enviada_em IS NULL
                """,
                (respostas_json, pontos, total, nota, motivo, int(id_tentativa)),
            )
            gravou = bool(cursor.rowcount)
            conn.commit()
            return gravou
        finally:
            conn.close()

    def liberar_segundas(self, pares: list[tuple[int, int]], disponivel_em, *, actor: str = "") -> None:
        """`disponivel_em` None = agora. Todos numa transação."""
        conn = self._connect()
        try:
            cursor = conn.cursor()
            for id_item, id_onboarding in pares:
                cursor.execute(
                    """
                    UPDATE treinamentos_segundas SET disponivel_em = COALESCE(?, GETDATE()), liberada_por = ?, liberada_em = GETDATE()
                    WHERE trilha_item_id = ? AND onboarding_id = ?
                    """,
                    (disponivel_em, actor, int(id_item), int(id_onboarding)),
                )
                if not cursor.rowcount:
                    cursor.execute(
                        """
                        INSERT INTO treinamentos_segundas (trilha_item_id, onboarding_id, disponivel_em, liberada_por)
                        VALUES (?, ?, COALESCE(?, GETDATE()), ?)
                        """,
                        (int(id_item), int(id_onboarding), disponivel_em, actor),
                    )
            conn.commit()
        finally:
            conn.close()

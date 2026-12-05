/* ============================================================================
   Limpar dias FUTUROS de escala de quem mudou de operação (manual, 05/12/2026)

   Apaga de dbo.wfm_escala_itens somente:
     - dos id_usuario informados em @ids;
     - dias de AMANHÃ em diante (hoje e passado ficam intactos);
     - em escalas de operações a que a pessoa NÃO pertence mais
       (sem vínculo em dbo.usuarios_operacoes, nem pela chave "OP::...").
   Nada é apagado da escala atual (operação vinculada hoje), nem das versões
   publicadas (wfm_escala_versoes, imutável), presenças, pausas ou auditoria.
   Cada operador/escala afetado ganha um registro em dbo.wfm_auditoria.

   COMO USAR
     1. Troque os 0 pelos id_usuario das operadoras.
     2. Rode tudo: o bloco termina em ROLLBACK (só mostra o que faria).
     3. Confira a PRÉVIA. Se estiver certa, troque ROLLBACK por COMMIT e rode de novo.
   ========================================================================== */
SET NOCOUNT ON;
SET XACT_ABORT ON;

DECLARE @ids TABLE (id_usuario INT PRIMARY KEY);
INSERT INTO @ids (id_usuario) VALUES (0), (0);   -- <<< ids das operadoras (troque os 0)

DECLARE @amanha DATE = DATEADD(day, 1, CAST(GETDATE() AS date));

IF OBJECT_ID('tempdb..#alvo') IS NOT NULL DROP TABLE #alvo;
SELECT i.id_item, i.operacao, i.id_operador, i.data
INTO #alvo
FROM dbo.wfm_escala_itens i
WHERE i.id_operador IN (SELECT id_usuario FROM @ids)
  AND i.data >= @amanha
  AND NOT EXISTS (
      SELECT 1 FROM dbo.usuarios_operacoes uo
      WHERE uo.id_usuario = i.id_operador
        AND (uo.operacao = i.operacao OR LEFT(i.operacao, LEN(uo.operacao) + 2) = uo.operacao + '::')
  );

-- PRÉVIA: o que será apagado (deve listar só a operação antiga, ex.: CRF / CRF::...)
SELECT id_operador, operacao, MIN(data) AS de, MAX(data) AS ate, COUNT(*) AS dias
FROM #alvo GROUP BY id_operador, operacao ORDER BY id_operador, operacao;

-- Conferência: dias que FICAM (operação atual) — não devem mudar
SELECT i.id_operador, i.operacao, COUNT(*) AS dias_que_ficam
FROM dbo.wfm_escala_itens i
WHERE i.id_operador IN (SELECT id_usuario FROM @ids) AND i.data >= @amanha
  AND i.id_item NOT IN (SELECT id_item FROM #alvo)
GROUP BY i.id_operador, i.operacao;

-- Trocas em aberto nesses dias (só informativo; avaliar à parte se aparecer algo)
SELECT t.id_troca, t.operacao, t.estado, t.id_solicitante, t.id_alvo, t.data_a, t.data_b
FROM dbo.wfm_trocas t
JOIN #alvo a ON a.operacao = t.operacao
            AND (t.id_solicitante = a.id_operador OR t.id_alvo = a.id_operador)
            AND (t.data_a = a.data OR t.data_b = a.data)
WHERE t.estado IN ('AGUARDANDO_B', 'AGUARDANDO_APROVACAO');

BEGIN TRANSACTION;

    INSERT INTO dbo.wfm_auditoria
        (operacao, id_usuario, usuario_nome, perfil, acao, entidade, entidade_id, antes_json, depois_json, justificativa, ip)
    SELECT a.operacao, NULL, 'Manutenção manual', 'tecnologia', 'limpar_dias_operacao_antiga', 'escala_item',
           CAST(a.id_operador AS VARCHAR(20)),
           CONCAT('{"dias": ', COUNT(*), ', "desde": "', CONVERT(CHAR(10), MIN(a.data), 23), '", "ate": "', CONVERT(CHAR(10), MAX(a.data), 23), '"}'),
           '{"dias": 0}',
           'Operadora mudou de operação: dias futuros da escala antiga removidos (autorizado por Paulo em 05/12/2026).',
           NULL
    FROM #alvo a GROUP BY a.operacao, a.id_operador;

    DELETE i FROM dbo.wfm_escala_itens i JOIN #alvo a ON a.id_item = i.id_item;
    SELECT @@ROWCOUNT AS dias_apagados;

ROLLBACK TRANSACTION;   -- <<< troque por COMMIT TRANSACTION depois de conferir a prévia

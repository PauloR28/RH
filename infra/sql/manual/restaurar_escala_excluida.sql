/* ============================================================================
   RESTAURAR ESCALA EXCLUÍDA (WFM) — roteiro MANUAL, executado por Paulo (SSMS/sqlcmd).
   NÃO é migration. Não rodar no automático. Rodar PASSO a PASSO, na ordem.

   Contexto: o "Excluir escala" do Conecta é LÓGICO quando a escala tem histórico
   (versões publicadas, presenças, trocas...): grava wfm_operacao_config.excluida = 1
   e ativa = 0 (e wfm_tipos_escala.ativo = 0 se for escala criada/tipo). Os dados
   (itens, versões, presenças, trocas, auditoria) permanecem. Só é apagada de vez a
   escala que NUNCA teve histórico — o PASSO 2 confirma qual foi o caso.
   ============================================================================ */

/* ---------- PASSO 0 — BACKUP COMPLETO DO BANCO (antes de qualquer coisa) -----
   BACKUP DATABASE [<NOME_DO_BANCO>] TO DISK = N'<CAMINHO>\antes_restaurar_escala_20261201.bak' WITH COPY_ONLY, COMPRESSION, CHECKSUM;
   (ou use o procedimento de backup normal da empresa; só siga se o backup concluir sem erro)
*/

/* ---------- PASSO 1 — ACHAR A ESCALA EXCLUÍDA (somente leitura) ------------ */
SELECT oc.operacao AS chave, oc.nome_escala, oc.ativa, oc.excluida, oc.atualizado_por, oc.atualizado_em
FROM dbo.wfm_operacao_config oc
WHERE oc.excluida = 1
ORDER BY oc.atualizado_em DESC;

SELECT TOP 20 criado_em, usuario_nome, perfil, acao, entidade_id, operacao
FROM dbo.wfm_auditoria
WHERE acao IN ('excluir_escala', 'excluir_tipo_escala')
ORDER BY criado_em DESC;   -- quem excluiu, quando e qual chave

/* ---------- PASSO 2 — CONFERIR SE O HISTÓRICO AINDA EXISTE (leitura) -------
   Troque o valor abaixo pela chave achada no PASSO 1 (ex.: 'CRF' ou 'CRF::NOME'). */
DECLARE @chave NVARCHAR(100) = N'TROCAR_PELA_CHAVE';

SELECT 'wfm_escalas' AS tabela, COUNT(*) AS linhas FROM dbo.wfm_escalas WHERE operacao = @chave
UNION ALL SELECT 'wfm_escala_itens', COUNT(*) FROM dbo.wfm_escala_itens WHERE operacao = @chave
UNION ALL SELECT 'wfm_escala_versoes', COUNT(*) FROM dbo.wfm_escala_versoes WHERE operacao = @chave
UNION ALL SELECT 'wfm_trocas', COUNT(*) FROM dbo.wfm_trocas WHERE operacao = @chave
UNION ALL SELECT 'wfm_presencas', COUNT(*) FROM dbo.wfm_presencas WHERE operacao = @chave
UNION ALL SELECT 'wfm_turnos', COUNT(*) FROM dbo.wfm_turnos WHERE operacao = @chave
UNION ALL SELECT 'wfm_operacao_config', COUNT(*) FROM dbo.wfm_operacao_config WHERE operacao = @chave
UNION ALL SELECT 'wfm_tipos_escala', COUNT(*) FROM dbo.wfm_tipos_escala WHERE chave = @chave;
/* Se escalas/itens/versões > 0  -> exclusão lógica, siga para o PASSO 3.
   Se tudo 0 e a escala sumiu -> foi exclusão física: PARE e avise (restaurar do backup do banco,
   em banco/schema separado, e copiar só as linhas dessa chave). */

/* ---------- PASSO 3 — SALVAR O ESTADO ATUAL (tabelas de segurança) --------- */
SELECT * INTO dbo.zz_bkp_20261201_wfm_operacao_config FROM dbo.wfm_operacao_config WHERE operacao = @chave;
SELECT * INTO dbo.zz_bkp_20261201_wfm_tipos_escala   FROM dbo.wfm_tipos_escala   WHERE chave = @chave;
/* (se o PASSO 3 já foi rodado, as tabelas existem: apague-as ou troque o sufixo de data) */

/* ---------- PASSO 4 — RESTAURAR (uma escala, em transação) ----------------- */
BEGIN TRAN;
    UPDATE dbo.wfm_operacao_config
       SET excluida = 0, ativa = 1, atualizado_por = N'Restauração manual (Paulo)', atualizado_em = GETDATE()
     WHERE operacao = @chave AND excluida = 1;
    DECLARE @n1 INT = @@ROWCOUNT;

    UPDATE dbo.wfm_tipos_escala SET ativo = 1, atualizado_em = GETDATE() WHERE chave = @chave;  -- só afeta escalas do tipo "criada"/TI
    DECLARE @n2 INT = @@ROWCOUNT;

    SELECT @n1 AS config_restaurada_deve_ser_1, @n2 AS tipo_reativado_0_ou_1;
    -- Se @n1 <> 1, faça ROLLBACK TRAN; e revise a chave. Estando certo:
-- COMMIT TRAN;
-- ROLLBACK TRAN;

/* ---------- PASSO 5 — CONFERÊNCIA ------------------------------------------
   a) rodar de novo o SELECT do PASSO 2 e comparar com o resultado de antes (mesmas contagens);
   b) abrir Conecta > Escalas: a escala volta à lista, com a versão publicada do mês;
   c) Relatórios > Escalados / Histórico: escolher a escala e o período e ver os valores;
   d) lembrar: se a supervisora também desativou/alterou algo depois, conferir o PASSO 1. */

/* ---------- DESFAZER (se algo sair errado) ---------------------------------
   UPDATE o SET o.excluida = b.excluida, o.ativa = b.ativa, o.atualizado_por = b.atualizado_por, o.atualizado_em = b.atualizado_em
     FROM dbo.wfm_operacao_config o JOIN dbo.zz_bkp_20261201_wfm_operacao_config b ON b.operacao = o.operacao;
*/

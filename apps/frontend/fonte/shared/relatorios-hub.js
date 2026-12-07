// Telas que migraram para "Relatórios e Históricos" (23/out/2026): tela antiga -> relatório da página nova.
// As rotas antigas continuam existindo só como redirecionamento (links, favoritos e notificações antigos).
export const TELA_ANTIGA_PARA_RELATORIO = {
  'screen-wfm-relatorios': 'wfm.resumo',
  'screen-wfm-auditoria': 'wfm.historico',
  'screen-monitoria-relatorios': 'monitoria.historico',
  'screen-analysis-candidates': 'rh.processos',
};
export const CHAVE_SELECAO_RELATORIO = 'rhub:selecao';
// Filtros iniciais vindos de outra tela (ex.: Equipes > nota do operador): { operador, preset, ini, fim }. Lido e apagado uma vez.
export const CHAVE_FILTROS_RELATORIO = 'rhub:filtros';

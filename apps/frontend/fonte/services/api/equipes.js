import { requisitar, requisitarArquivo } from './core.js?v=20261208-treinamento-provas';

// Controle de Equipes e Turnos. Presença, escala e horários usam as rotas do WFM; aqui só a equipe, as monitorias e o Mural da operação.
const JSON_HEADERS = { 'Content-Type': 'application/json' };
const enviar = (caminho, metodo, corpo) =>
  requisitar(caminho, { method: metodo, headers: JSON_HEADERS, body: JSON.stringify(corpo || {}) });

export const lerContextoEquipes = (idSupervisor = '') =>
  requisitar(`/equipes/contexto${idSupervisor ? `?id_supervisor=${encodeURIComponent(idSupervisor)}` : ''}`, { method: 'GET' });
export const listarCandidatosEquipe = () => requisitar('/equipes/candidatos', { method: 'GET' });
export const listarSupervisoresDestinoEquipe = () => requisitar('/equipes/supervisores-destino', { method: 'GET' });
export const listarSupervisoresOperacaoEquipe = (operacao) => requisitar(`/equipes/operacoes/${encodeURIComponent(operacao)}/supervisores`, { method: 'GET' });
export const adicionarOperadorEquipe = (idOperador) => enviar('/equipes/operadores', 'POST', { id_operador: idOperador });
export const removerOperadorEquipe = (idOperador, idNovoSupervisor = null) =>
  enviar(`/equipes/operadores/${encodeURIComponent(idOperador)}/remover`, 'POST', { id_novo_supervisor: idNovoSupervisor });
// Janela de resumo do operador (etapa 7): leitura, histórico paginado, exportação e férias. Escopo e permissões no servidor.
const idOp = (id) => encodeURIComponent(id);
export const lerResumoOperadorEquipe = (idOperador, pagina = 1, limite = 5) =>
  requisitar(`/equipes/operadores/${idOp(idOperador)}/resumo?pagina=${encodeURIComponent(pagina)}&limite=${encodeURIComponent(limite)}`, { method: 'GET' });
export const lerPresencasOperadorEquipe = (idOperador, pagina = 1, limite = 5) =>
  requisitar(`/equipes/operadores/${idOp(idOperador)}/presencas?pagina=${encodeURIComponent(pagina)}&limite=${encodeURIComponent(limite)}`, { method: 'GET' });
export const exportarPresencaOperadorEquipe = (idOperador, dataIni, dataFim, formato = 'xlsx') =>
  requisitarArquivo(`/equipes/operadores/${idOp(idOperador)}/presencas/exportar?data_ini=${encodeURIComponent(dataIni)}&data_fim=${encodeURIComponent(dataFim)}&formato=${encodeURIComponent(formato)}`, { method: 'GET' });
export const atribuirFeriasOperadorEquipe = (idOperador, dados) => enviar(`/equipes/operadores/${idOp(idOperador)}/ferias`, 'POST', dados);
export const lerMonitoriasEquipe = (idSupervisor = '', dias = 90) =>
  requisitar(`/equipes/monitorias?dias=${encodeURIComponent(dias)}${idSupervisor ? `&id_supervisor=${encodeURIComponent(idSupervisor)}` : ''}`, { method: 'GET' });

// Mural com escopo da operação (mesmo contrato de services/api/mural.js).
export const API_MURAL_EQUIPE = {
  listar: (statusFiltro = '') => requisitar(`/equipes/mural${statusFiltro ? `?status_filtro=${encodeURIComponent(statusFiltro)}` : ''}`, { method: 'GET' }),
  ambientes: () => requisitar('/equipes/mural/ambientes', { method: 'GET' }),
  criar: (payload) => enviar('/equipes/mural', 'POST', payload),
  atualizar: (id, payload) => enviar(`/equipes/mural/${encodeURIComponent(id)}`, 'PUT', payload),
  arquivar: (id) => requisitar(`/equipes/mural/${encodeURIComponent(id)}/arquivar`, { method: 'POST' }),
  restaurar: (id) => requisitar(`/equipes/mural/${encodeURIComponent(id)}/restaurar`, { method: 'POST' }),
  publicar: (id, ambientes = []) => enviar(`/equipes/mural/${encodeURIComponent(id)}/publicar`, 'POST', { ambientes }),
  excluir: (id) => requisitar(`/equipes/mural/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  upload: (arquivo) => {
    const formData = new FormData();
    formData.append('arquivo', arquivo);
    return requisitar('/equipes/mural/imagens', { method: 'POST', body: formData });
  },
};

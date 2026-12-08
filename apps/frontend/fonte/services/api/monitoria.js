import { lerSessaoAutenticacao, requisitar, requisitarArquivo } from './core.js?v=20261208-treinamento-provas';

const JSON_HEADERS = { 'Content-Type': 'application/json' };

function consulta(params = {}) {
  const partes = Object.entries(params)
    .filter(([, valor]) => valor !== undefined && valor !== null && valor !== '' && valor !== false && valor !== 0)
    .map(([chave, valor]) => `${encodeURIComponent(chave)}=${encodeURIComponent(valor === true ? 'true' : valor)}`);
  return partes.length ? `?${partes.join('&')}` : '';
}

const enviar = (caminho, metodo, corpo) =>
  requisitar(caminho, { method: metodo, headers: JSON_HEADERS, body: JSON.stringify(corpo || {}) });

// --- contexto / organização ---------------------------------------------
// O gancho global (global.js) e a tela pedem o contexto ao mesmo tempo ao abrir a Monitoria:
// chamadas simultâneas compartilham a mesma requisição (uma ida ao banco em vez de duas).
let contextoEmAndamento = null;
// Última resposta, por token: cada troca de aba remonta a tela da Monitoria, e sem isso ela
// esperava o contexto de novo antes de pedir os dados da aba (Planos/Relatórios/Formulários
// pareciam lentos). A tela mostra o valor em cache na hora e revalida em segundo plano.
let contextoCache = null;
const VALIDADE_CONTEXTO_MS = 5 * 60 * 1000;
export const lerContextoMonitoria = () => {
  if (!contextoEmAndamento) {
    const token = lerSessaoAutenticacao().token;
    contextoEmAndamento = requisitar('/monitoria/contexto', { method: 'GET' })
      .then((dados) => {
        contextoCache = { token, dados, em: Date.now() };
        return dados;
      })
      .finally(() => {
        contextoEmAndamento = null;
      });
  }
  return contextoEmAndamento;
};
// Leitura síncrona do cache (propriedade, não export nomeado: um comum.js novo com um
// monitoria.js antigo em cache do navegador só não usa o cache, em vez de quebrar o import).
lerContextoMonitoria.emCache = () => {
  const token = lerSessaoAutenticacao().token;
  if (!contextoCache || !token || contextoCache.token !== token || Date.now() - contextoCache.em > VALIDADE_CONTEXTO_MS) return null;
  return contextoCache.dados;
};
export const escolherDesignOperacao = (operacao) => enviar('/monitoria/tema', 'PUT', { operacao });
// Correções.txt (24/set/2026, item 5/13): equipes/catálogo mudam pouco — cache
// HTTP (ETag/Cache-Control, ver services/http_cache.py) em vez de 'no-store'.
export const listarEquipesMonitoria = (operacao = '') =>
  requisitar(`/monitoria/equipes${consulta({ operacao })}`, { method: 'GET', cache: 'default' });
export const salvarEquipeMonitoria = (payload, idEquipe = null) =>
  enviar(idEquipe ? `/monitoria/equipes/${idEquipe}` : '/monitoria/equipes', idEquipe ? 'PUT' : 'POST', payload);
export const listarCatalogoMonitoria = (tipo, operacao = '', incluirInativos = false) =>
  requisitar(`/monitoria/catalogo${consulta({ tipo, operacao, incluir_inativos: incluirInativos })}`, { method: 'GET', cache: 'default' });
export const salvarCatalogoMonitoria = (payload, idItem = null) =>
  enviar(idItem ? `/monitoria/catalogo/${idItem}` : '/monitoria/catalogo', idItem ? 'PUT' : 'POST', payload);
export const listarTiposAtendimento = () => requisitar('/monitoria/tipos-atendimento', { method: 'GET' });
export const salvarTipoAtendimento = (payload, idItem = null) =>
  enviar(idItem ? `/monitoria/tipos-atendimento/${idItem}` : '/monitoria/tipos-atendimento', idItem ? 'PUT' : 'POST', payload);
export const excluirTipoAtendimento = (idItem) => requisitar(`/monitoria/tipos-atendimento/${idItem}`, { method: 'DELETE' });

// --- usuários da monitoria ------------------------------------------------
export const listarUsuariosMonitoria = () => requisitar('/monitoria/usuarios', { method: 'GET' });
export const criarUsuarioMonitoria = (payload) => enviar('/monitoria/usuarios', 'POST', payload);
export const atualizarUsuarioMonitoria = (id, payload) => enviar(`/monitoria/usuarios/${id}`, 'PUT', payload);
export const lerVinculosUsuarioMonitoria = (id) => requisitar(`/monitoria/usuarios/${id}/vinculos`, { method: 'GET' });
export const salvarVinculosUsuarioMonitoria = (id, payload) => enviar(`/monitoria/usuarios/${id}/vinculos`, 'PUT', payload);
export const transferirSupervisao = (payload) => enviar('/monitoria/supervisao/transferir', 'POST', payload);
// QA T2-TRC-02/03: Operador ou Supervisor muda de operação.
export const transferirOperacaoUsuario = (id, payload) => enviar(`/monitoria/usuarios/${id}/transferir-operacao`, 'POST', payload);
export const lerAmbienteOperacao = (chave) => requisitar(`/monitoria/operacoes/${encodeURIComponent(chave)}/ambiente`, { method: 'GET' });
export const salvarAmbienteOperacao = (chave, payload) => enviar(`/monitoria/operacoes/${encodeURIComponent(chave)}/ambiente`, 'PUT', payload);
export const lerModulosOperacao = (chave) => requisitar(`/monitoria/operacoes/${encodeURIComponent(chave)}/modulos`, { method: 'GET' });
export const salvarModulosOperacao = (chave, funcoes) => enviar(`/monitoria/operacoes/${encodeURIComponent(chave)}/modulos`, 'PUT', { funcoes });
export const liberarTrocaDesign = (id) => enviar(`/monitoria/usuarios/${id}/liberar-design`, 'POST', {});
export const trocarSenhaInicial = (payload) => enviar('/auth/me/senha-inicial', 'POST', payload);

// --- matriz ----------------------------------------------------------------
export const lerMatriz = (operacao, emUso = false) =>
  requisitar(`/monitoria/matriz${consulta({ operacao, em_uso: emUso })}`, { method: 'GET' });
export const listarVersoesMatriz = (operacao, idMatriz = '') =>
  requisitar(`/monitoria/matriz/versoes${consulta({ operacao, id_matriz: idMatriz })}`, { method: 'GET' });
export const lerVersaoMatriz = (idVersao) => requisitar(`/monitoria/matriz/versoes/${idVersao}`, { method: 'GET' });
export const salvarMatriz = (operacao, config, observacao = '', idMatriz = null) =>
  enviar(`/monitoria/matriz${consulta({ operacao })}`, 'PUT', { config, observacao, id_matriz: idMatriz || null });
// Formulários (vários por operação, um ativo) — Correções 27/set/2026.
export const listarFormulariosMatriz = (operacao) =>
  requisitar(`/monitoria/matriz/formularios${consulta({ operacao })}`, { method: 'GET' });
export const listarFormulariosGeral = (filtros = {}) =>
  requisitar(`/monitoria/matriz/formularios-lista${consulta(filtros)}`, { method: 'GET' });
export const alterarSituacaoFormulario = (idMatriz, acao) =>
  enviar(`/monitoria/matriz/formularios/${idMatriz}/situacao/${acao}`, 'POST', {});
export const duplicarFormularioMatriz = (payload) => enviar('/monitoria/matriz/formularios/duplicar', 'POST', payload);
export const ativarFormularioMatriz = (operacao, idMatriz) =>
  enviar(`/monitoria/matriz/formularios/${idMatriz}/ativar${consulta({ operacao })}`, 'POST', {});
export const restaurarVersaoMatriz = (idVersao, observacao = '') =>
  enviar(`/monitoria/matriz/versoes/${idVersao}/restaurar`, 'POST', { observacao });
// Exclusão lógica de monitoria (somente Administrador).
export const excluirMonitoria = (ref, motivo, confirmacao) =>
  enviar(`/monitoria/monitorias/${encodeURIComponent(ref)}/excluir`, 'POST', { motivo, confirmacao });
export const restaurarMonitoria = (idMonitoria, motivo = '') =>
  enviar(`/monitoria/monitorias/${idMonitoria}/restaurar`, 'POST', { motivo });
export const listarMonitoriasExcluidas = () => requisitar('/monitoria/monitorias-excluidas', { method: 'GET' });

// --- realização / consulta -------------------------------------------------
export const listarOperadoresMonitoria = (operacao) =>
  requisitar(`/monitoria/operadores${consulta({ operacao })}`, { method: 'GET' });
export const realizarMonitoria = (payload, idRascunho = 0) =>
  enviar(`/monitoria/monitorias${consulta({ id_rascunho: idRascunho })}`, 'POST', payload);
export const listarMonitorias = (filtros = {}) => requisitar(`/monitoria/monitorias${consulta(filtros)}`, { method: 'GET' });
export const lerMonitoria = (ref) => requisitar(`/monitoria/monitorias/${encodeURIComponent(ref)}`, { method: 'GET' });
export const calcularPrevia = (operacao, respostas) => enviar('/monitoria/calcular', 'POST', { operacao, respostas });
export const listarRascunhos = () => requisitar('/monitoria/rascunhos', { method: 'GET' });
export const salvarRascunho = (payload, id = null) =>
  enviar(id ? `/monitoria/rascunhos/${id}` : '/monitoria/rascunhos', id ? 'PUT' : 'POST', payload);
export const descartarRascunho = (id) => requisitar(`/monitoria/rascunhos/${id}`, { method: 'DELETE' });

// --- fluxo ------------------------------------------------------------------
export const aplicarFeedback = (ref, payload) => enviar(`/monitoria/monitorias/${ref}/feedback`, 'POST', payload);
export const confirmarMonitoria = (ref) => enviar(`/monitoria/monitorias/${ref}/confirmar`, 'POST', {});
export const contestarMonitoria = (ref, payload) => enviar(`/monitoria/monitorias/${ref}/contestar`, 'POST', payload);
export const replicarContestacao = (ref, texto) => enviar(`/monitoria/monitorias/${ref}/replica`, 'POST', { texto });
export const reanalisarContestacao = (ref, payload) => enviar(`/monitoria/monitorias/${ref}/reanalise`, 'POST', payload);
export function anexarEvidencia(ref, arquivo) {
  const corpo = new FormData();
  corpo.append('arquivo', arquivo);
  return requisitar(`/monitoria/monitorias/${ref}/anexos`, { method: 'POST', body: corpo });
}
export const baixarEvidencia = (idAnexo) => requisitarArquivo(`/monitoria/anexos/${idAnexo}`, { method: 'GET' });

// --- planos de ação ---------------------------------------------------------
export const listarPlanos = (filtros = {}) => requisitar(`/monitoria/planos${consulta(filtros)}`, { method: 'GET' });
export const lerPlano = (id) => requisitar(`/monitoria/planos/${id}`, { method: 'GET' });
export const criarPlano = (payload) => enviar('/monitoria/planos', 'POST', payload);
export const revisarPlano = (id, payload) => enviar(`/monitoria/planos/${id}`, 'PUT', payload);

// --- análise / saída --------------------------------------------------------
export const lerDashboard = (filtros = {}) => requisitar(`/monitoria/dashboard${consulta(filtros)}`, { method: 'GET' });
export const lerRelatorio = (tipo, filtros = {}) =>
  requisitar(`/monitoria/relatorios/${tipo}${consulta(filtros)}`, { method: 'GET' });
export const exportarRelatorio = (tipo, formato, filtros = {}) =>
  requisitarArquivo(`/monitoria/relatorios/${tipo}/exportar${consulta({ ...filtros, formato })}`, { method: 'GET' });
export const exportarMonitorias = (ids, formato = 'xlsx') =>
  requisitarArquivo(`/monitoria/exportar/monitorias${consulta({ formato })}`, { method: 'POST', headers: JSON_HEADERS, body: JSON.stringify({ ids }) });
export const listarDestinatarios = (ids) => requisitar(`/monitoria/destinatarios${consulta({ ids: ids.join(',') })}`, { method: 'GET' });
export const compartilharMonitorias = (payload) => enviar('/monitoria/compartilhar', 'POST', payload);
export const listarLogsMonitoria = (filtros = {}) => requisitar(`/monitoria/logs${consulta(filtros)}`, { method: 'GET' });

// --- guia / configuração / risco / identidade ---------------------------------
export const listarGuia = (todos = false) => requisitar(`/monitoria/guia${consulta({ todos })}`, { method: 'GET' });
export const salvarGuia = (payload, id = null) =>
  enviar(id ? `/monitoria/guia/${id}` : '/monitoria/guia', id ? 'PUT' : 'POST', payload);
export const lerConfigMonitoria = () => requisitar('/monitoria/config', { method: 'GET' });
export const salvarConfigMonitoria = (payload) => enviar('/monitoria/config', 'PUT', payload);
export const executarZonaDeRisco = (acao, payload) => enviar(`/monitoria/risco/${acao}`, 'POST', payload);
export const listarIdentidadeOperacoes = () => requisitar('/monitoria/identidade', { method: 'GET' });
export const salvarCorOperacao = (operacao, cor) => enviar(`/monitoria/identidade/${operacao}`, 'PUT', { cor_primaria: cor });
export function enviarLogoOperacao(operacao, arquivo) {
  const corpo = new FormData();
  corpo.append('arquivo', arquivo);
  return requisitar(`/monitoria/identidade/${operacao}/logo`, { method: 'POST', body: corpo });
}

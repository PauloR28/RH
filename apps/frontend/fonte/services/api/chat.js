import { requisitar, requisitarArquivo } from './core.js';

// Chat interno (Etapa 1, 13/11/2026). Regras, escopo de Unidade e quem envia ficam no servidor (/chat/*).
const JSON_HEADERS = { 'Content-Type': 'application/json' };
const q = encodeURIComponent;

export const listarCanaisChat = () => requisitar('/chat/canais', { method: 'GET' });
export const listarMensagensChat = (idCanal, antesDe = null) =>
  requisitar(`/chat/canais/${q(idCanal)}/mensagens${antesDe ? `?antes_de=${q(antesDe)}` : ''}`, { method: 'GET' });
export const enviarMensagemChat = (idCanal, texto, respondeA = null, mencoes = []) =>
  requisitar(`/chat/canais/${q(idCanal)}/mensagens`, { method: 'POST', headers: JSON_HEADERS, body: JSON.stringify({ texto, responde_a: respondeA, mencoes }) });
// Quem pode ser marcado com @ neste canal (as pessoas que o veem).
export const listarMarcaveisChat = (idCanal) => requisitar(`/chat/canais/${q(idCanal)}/marcaveis`, { method: 'GET' });
export const marcarLidoChat = (idCanal, ateId = null) =>
  requisitar(`/chat/canais/${q(idCanal)}/lido`, { method: 'POST', headers: JSON_HEADERS, body: JSON.stringify({ ate_id: ateId }) });
export const editarMensagemChat = (idMensagem, texto) =>
  requisitar(`/chat/mensagens/${q(idMensagem)}`, { method: 'PUT', headers: JSON_HEADERS, body: JSON.stringify({ texto }) });

// Configurar canais (Etapa 2): só com chat.administrar; o servidor confere a Unidade e as regras do Geral.
export const listarUnidadesAdminChat = () => requisitar('/chat/admin/unidades', { method: 'GET' });
export const listarCanaisAdminChat = (unidade) => requisitar(`/chat/admin/canais?unidade=${q(unidade)}`, { method: 'GET' });
export const criarCanalChat = (corpo) => requisitar('/chat/admin/canais', { method: 'POST', headers: JSON_HEADERS, body: JSON.stringify(corpo) });
export const editarCanalChat = (idCanal, corpo) =>
  requisitar(`/chat/admin/canais/${q(idCanal)}`, { method: 'PUT', headers: JSON_HEADERS, body: JSON.stringify(corpo) });
export const listarPessoasDoCanalChat = (idCanal) => requisitar(`/chat/admin/canais/${q(idCanal)}/pessoas`, { method: 'GET' });
export const tirarPessoaDoCanalChat = (idCanal, idUsuario) => requisitar(`/chat/admin/canais/${q(idCanal)}/pessoas/${q(idUsuario)}`, { method: 'DELETE' });
export const arquivarCanalChat = (idCanal) => requisitar(`/chat/admin/canais/${q(idCanal)}/arquivar`, { method: 'POST' });

// Anexos (Etapa 3): 1 arquivo por mensagem, texto opcional. O servidor confere tipo pelo conteúdo, tamanho e o canal.
export const enviarAnexoChat = (idCanal, arquivo, texto = '', respondeA = null, mencoes = []) => {
  const corpo = new FormData();
  corpo.append('arquivo', arquivo, arquivo.name);
  corpo.append('texto', texto || '');
  if (respondeA) corpo.append('responde_a', String(respondeA));
  if (mencoes.length) corpo.append('mencoes', mencoes.join(','));
  return requisitar(`/chat/canais/${q(idCanal)}/mensagens/anexo`, { method: 'POST', body: corpo });
};
export const baixarAnexoChat = (idAnexo) => requisitarArquivo(`/chat/anexos/${q(idAnexo)}`, { method: 'GET' });
// Imagem mostrada no balão/visor do chat (30/11/2026): o servidor audita como "anexo_visualizado" (Baixar = "anexo_baixado").
export const verImagemAnexoChat = (idAnexo) => requisitarArquivo(`/chat/anexos/${q(idAnexo)}?miniatura=1`, { method: 'GET' });

// Conversa direta (Etapa 4): só pessoas da mesma Unidade, pela regra da Unidade (o servidor decide quem aparece).
export const listarPessoasDmChat = () => requisitar('/chat/diretas/pessoas', { method: 'GET' });
export const abrirDmChat = (idUsuario, unidade = null) =>
  requisitar('/chat/diretas', { method: 'POST', headers: JSON_HEADERS, body: JSON.stringify({ id_usuario: idUsuario, unidade }) });
// Regra da conversa direta por Unidade (só chat.administrar): especificas | livre | desligada. Em "especificas", `pessoas` (ids) e `perfis` (cargos) conversam direto com qualquer pessoa da Unidade.
export const listarUnidadesRegraDmChat = () => requisitar('/chat/admin/unidades', { method: 'GET' });
export const definirRegraDmChat = (unidade, regra, pessoas = [], perfis = []) =>
  requisitar(`/chat/admin/unidades/${q(unidade)}/dm`, { method: 'PUT', headers: JSON_HEADERS, body: JSON.stringify({ regra, pessoas, perfis }) });
// Ícone do Chat no topo por Unidade (só chat.administrar).
export const definirIconeChat = (unidade, icone) =>
  requisitar(`/chat/admin/unidades/${q(unidade)}/icone`, { method: 'PUT', headers: JSON_HEADERS, body: JSON.stringify({ icone }) });
// Prazo de guarda das mensagens (Etapa 7, só o Administrador). Encurtar com mensagens vencidas exige confirmar = true.
export const obterRetencaoChat = () => requisitar('/chat/admin/retencao', { method: 'GET' });
export const previaRetencaoChat = (meses) => requisitar(`/chat/admin/retencao/previa?meses=${q(meses)}`, { method: 'GET' });
export const definirRetencaoChat = (meses, confirmar = false) =>
  requisitar('/chat/admin/retencao', { method: 'PUT', headers: JSON_HEADERS, body: JSON.stringify({ retencao_meses: meses, confirmar }) });

// Curtir = "li a mensagem" (Etapa 5). Em Comunicados confirma a leitura e tira o pendente.
export const curtirMensagemChat = (idMensagem) => requisitar(`/chat/mensagens/${q(idMensagem)}/curtir`, { method: 'POST' });
export const descurtirMensagemChat = (idMensagem) => requisitar(`/chat/mensagens/${q(idMensagem)}/curtir`, { method: 'DELETE' });

// Relatório de leitura de um comunicado (só autor e chat.administrar; o servidor confere).
export const relatorioLeituraChat = (idMensagem) => requisitar(`/chat/mensagens/${q(idMensagem)}/leitura`, { method: 'GET' });
export const exportarLeituraChat = (idMensagem) => requisitarArquivo(`/chat/mensagens/${q(idMensagem)}/leitura/exportar`, { method: 'GET' });

// Busca de mensagens (Etapa 6): só no que a pessoa vê, 20 por página; e abrir a conversa em volta de uma mensagem.
// `canal` (opcional) restringe a uma conversa: usado pela busca dentro da conversa (27/11/2026).
// `dias` (opcional): 30 (padrão do servidor), 90, 365 ou 0 = tudo.
export const buscarMensagensChat = (termo, antesDe = null, canal = null, dias = null) =>
  requisitar(`/chat/busca?q=${q(termo)}${antesDe ? `&antes_de=${q(antesDe)}` : ''}${canal ? `&canal=${q(canal)}` : ''}${dias !== null ? `&dias=${q(dias)}` : ''}`, { method: 'GET' });
export const listarMensagensEmVoltaChat = (idCanal, idMensagem) =>
  requisitar(`/chat/canais/${q(idCanal)}/mensagens?em_volta_de=${q(idMensagem)}`, { method: 'GET' });

// Moderação (V094): aba Conversas em Tecnologia > Chat. Exportar exige chat.exportar; editar, excluir e fechar exigem chat.moderar.
const consulta = (f) => Object.entries(f).filter(([, v]) => v !== '' && v != null).map(([k, v]) => `${k}=${q(v)}`).join('&');
export const listarConversasChat = (filtro) => requisitar(`/chat/moderacao/conversas?${consulta(filtro)}`, { method: 'GET' });
export const exportarConversasChat = (filtro, formato) =>
  requisitarArquivo(`/chat/moderacao/conversas/exportar?${consulta({ ...filtro, formato, pagina: '' })}`, { method: 'GET' });
export const editarMensagemModeracaoChat = (idMensagem, texto) =>
  requisitar(`/chat/moderacao/mensagens/${q(idMensagem)}`, { method: 'PUT', headers: JSON_HEADERS, body: JSON.stringify({ texto }) });
export const excluirMensagemModeracaoChat = (idMensagem) => requisitar(`/chat/moderacao/mensagens/${q(idMensagem)}`, { method: 'DELETE' });
export const fecharCanalChat = (idCanal) => requisitar(`/chat/moderacao/canais/${q(idCanal)}/fechar`, { method: 'POST' });
export const reabrirCanalChat = (idCanal) => requisitar(`/chat/moderacao/canais/${q(idCanal)}/reabrir`, { method: 'POST' });

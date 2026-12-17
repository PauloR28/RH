import { useEffect, useState } from '../infraestrutura-react.js';
import { lerSessaoAutenticacao, urlTempoReal } from '../services/api/core.js';
import { listarCanaisChat, listarMensagensChat } from '../services/api/chat.js?v=20261217-chat-ti';
import { avisarMensagemChat, cancelarAvisosChat, prepararSomChat } from './chat-notificacoes.js?v=20261217-chat-ti';
import { limparImagensChat } from './chat-imagens.js?v=20261217-chat-ti';

// Chat interno (Etapa 1): UMA conexão em tempo real por aba, compartilhada pelo ícone do topo e pela tela do chat.
// O servidor decide tudo (quem vê cada canal, quem envia); aqui só guardamos a lista de canais e as não lidas.
// Se a conexão cai: tenta de novo com espera crescente (1, 2, 4… até 30 s) e, enquanto isso, consulta a cada 15 s.

const CONSULTA_SEM_CONEXAO_MS = 15000;
const PING_MS = 25000;
const ESPERA_MAXIMA_MS = 30000;
const FECHA_SEM_SESSAO = 4401;
const FECHA_SEM_PERMISSAO = 4403;
const FECHA_LIMITE = 4429; // conexões demais da mesma pessoa (máx. 5): não insiste; a consulta periódica segue
// Chat desligado em todas as Unidades da pessoa: sem conexão; confere de novo de tempos em tempos (a Unidade pode ligar).
const RECHECAR_DESLIGADO_MS = 5 * 60000;
// Releitura pedida pelo tempo real (canal mudou, conversa desconhecida): junta os pedidos de 1 s numa leitura só.
const RELEITURA_MS = 1000;

const estado = { canais: [], diretas: [], dmDisponivel: false, icone: 'chat-circle', eu: null, carregado: false, conectado: false, erro: '' };
const ouvintes = new Set();
const ouvintesMensagem = new Set();
let iniciado = false;
let socket = null;
let tentativas = 0;
let timerReconectar = null;
let timerConsulta = null;
let timerPing = null;
let canalAberto = null;
let timerRechecar = null;
let tituloBase = '';
// Sobe a cada pararChat (sair/trocar de login): resposta atrasada da sessão anterior é descartada.
let geracao = 0;
const jaContadas = new Set();
let leituraEmCurso = null;
let lerDeNovo = false;
let timerReleitura = null;

function avisar() {
  const copia = { ...estado, canais: [...estado.canais], diretas: [...estado.diretas] };
  ouvintes.forEach((fn) => fn(copia));
  atualizarTitulo();
}

export function totalNaoLidas() {
  return [...estado.canais, ...estado.diretas].reduce((soma, canal) => soma + (Number(canal.nao_lidas) || 0), 0);
}

// Atualiza um canal OU uma conversa direta pelo id (as duas listas usam o mesmo id de chat_canais).
function mudarConversa(id, mudar) {
  estado.canais = estado.canais.map((c) => (c.id === id ? mudar(c) : c));
  estado.diretas = estado.diretas.map((c) => (c.id === id ? mudar(c) : c));
}

// Contador de não lidas no título da aba: "(3) Conecta".
function atualizarTitulo() {
  if (typeof document === 'undefined') return;
  const atual = document.title.replace(/^\(\d+\+?\)\s*/, '');
  if (!tituloBase || atual !== tituloBase) tituloBase = atual;
  const total = totalNaoLidas();
  const novo = total > 0 ? `(${total > 99 ? '99+' : total}) ${tituloBase}` : tituloBase;
  if (document.title !== novo) document.title = novo;
}

// Uma releitura por vez: quem pede durante uma leitura espera a próxima (que já traz o que mudou), sem empilhar pedidos.
export function recarregarCanais() {
  if (leituraEmCurso) {
    lerDeNovo = true;
    return leituraEmCurso;
  }
  const minha = geracao;
  const leitura = (async () => {
    do {
      lerDeNovo = false;
      await lerCanais();
    } while (lerDeNovo && minha === geracao);
  })().finally(() => {
    if (leituraEmCurso === leitura) leituraEmCurso = null;
  });
  leituraEmCurso = leitura;
  return leitura;
}

function agendarReleitura() {
  clearTimeout(timerReleitura);
  timerReleitura = setTimeout(() => {
    timerReleitura = null;
    recarregarCanais();
  }, RELEITURA_MS);
}

// Conversa à vista de verdade: aberta nesta aba, aba visível E janela com foco. Janela visível mas sem foco (lado a lado
// com outra janela/app) não conta: a pessoa pode não estar olhando, então o aviso sai (bug 01/12/2026).
function conversaAVista(idCanal) {
  if (idCanal !== canalAberto || document.visibilityState !== 'visible') return false;
  return typeof document.hasFocus !== 'function' || document.hasFocus();
}

const nomeDaConversa = (conversa) => (conversa ? (conversa.tipo === 'direta' ? 'conversa direta' : conversa.nome) : 'uma conversa nova');

// Sem tempo real (consulta a cada 15 s) não chega evento de mensagem: o aviso sai quando as não lidas de uma conversa
// sobem entre duas leituras. Busca a última mensagem dela (GET, não marca lida) para ter o mesmo id do tempo real:
// assim uma mensagem avisa uma vez só, entre abas e entre os dois modos (bug 01/12/2026: no modo consulta não avisava).
function avisarPelaConsulta(antes) {
  const eu = estado.eu;
  if (!eu || estado.conectado) return;
  [...estado.canais, ...estado.diretas].forEach((conversa) => {
    if ((Number(conversa.nao_lidas) || 0) <= (antes.get(conversa.id) || 0)) return;
    const minha = geracao;
    listarMensagensChat(conversa.id)
      .then((resposta) => {
        if (minha !== geracao) return;
        const ultima = [...(resposta?.mensagens || [])].reverse().find((m) => m.autor_login !== eu.login);
        if (!ultima) return;
        avisarMensagemChat({
          login: eu.login,
          idMensagem: ultima.id,
          autor: ultima.autor_nome,
          nomeConversa: nomeDaConversa(conversa),
          vendo: conversaAVista(conversa.id),
          aoClicar: () => ouvintesMensagem.forEach((fn) => fn({ tipo: 'abrir', id_canal: conversa.id })),
        });
      })
      .catch(() => {});
  });
}

async function lerCanais() {
  const minha = geracao;
  // Não lidas antes desta leitura (só depois da primeira: o que já estava pendente ao entrar não vira aviso).
  const antes = estado.carregado ? new Map([...estado.canais, ...estado.diretas].map((c) => [c.id, Number(c.nao_lidas) || 0])) : null;
  try {
    const resposta = await listarCanaisChat();
    if (minha !== geracao) return;
    const ajustar = (canal) => ({
      ...canal,
      nao_lidas: canal.id === canalAberto && document.visibilityState === 'visible' ? 0 : canal.nao_lidas,
      mencoes_nao_lidas: canal.id === canalAberto && document.visibilityState === 'visible' ? 0 : canal.mencoes_nao_lidas,
    });
    estado.canais = (resposta?.canais || []).map(ajustar);
    estado.diretas = (resposta?.diretas || []).map(ajustar);
    estado.dmDisponivel = Boolean(resposta?.dm_disponivel);
    estado.eu = resposta?.eu || null;
    estado.icone = resposta?.icone || 'chat-circle';
    estado.erro = '';
    if (antes) avisarPelaConsulta(antes);
  } catch (erro) {
    if (minha !== geracao) return;
    estado.erro = erro?.message || 'Não foi possível carregar o Chat.';
  }
  estado.carregado = true;
  avisar();
}

function pararConsulta() {
  clearInterval(timerConsulta);
  timerConsulta = null;
}

function iniciarConsulta() {
  if (timerConsulta) return;
  timerConsulta = setInterval(() => {
    if (!semSessao()) recarregarCanais();
    ouvintesMensagem.forEach((fn) => fn({ tipo: 'consulta' }));
  }, CONSULTA_SEM_CONEXAO_MS);
}

// Saiu do Conecta (logout ou sessão expirada): desliga a conexão e limpa o contador.
function semSessao() {
  if (lerSessaoAutenticacao().token) return false;
  pararChat();
  return true;
}

function aoReceber(evento) {
  let dado = null;
  try {
    dado = JSON.parse(evento.data);
  } catch {
    return;
  }
  if (dado?.tipo === 'pronto') {
    tentativas = 0;
    estado.conectado = true;
    pararConsulta();
    recarregarCanais();
    ouvintesMensagem.forEach((fn) => fn({ tipo: 'reconectou' }));
    return;
  }
  if (dado?.tipo === 'canais') {
    // A configuração de algum canal mudou: relê a lista e pede ao servidor para recalcular os canais desta conexão.
    agendarReleitura();
    if (socket && socket.readyState === WebSocket.OPEN) {
      socket.send(JSON.stringify({ tipo: 'sync', operacao: operacaoAtiva(lerSessaoAutenticacao().token) }));
    }
    ouvintesMensagem.forEach((fn) => fn(dado));
    return;
  }
  if (dado?.tipo === 'curtida') {
    ouvintesMensagem.forEach((fn) => fn(dado));
    return;
  }
  if ((dado?.tipo === 'editada' || dado?.tipo === 'atualizada') && dado.mensagem) {
    ouvintesMensagem.forEach((fn) => fn(dado));
    return;
  }
  if (dado?.tipo !== 'mensagem' || !dado.mensagem) return;
  const minha = estado.eu && dado.mensagem.autor_login === estado.eu.login;
  const vendo = dado.id_canal === canalAberto && document.visibilityState === 'visible';
  const vendoDeVerdade = conversaAVista(dado.id_canal);
  const conversa = [...estado.canais, ...estado.diretas].find((c) => c.id === dado.id_canal);
  // A mesma mensagem chegando de novo (reenvio do servidor/reconexão) não conta duas vezes.
  const repetida = jaContadas.has(dado.mensagem.id);
  jaContadas.add(dado.mensagem.id);
  if (jaContadas.size > 200) jaContadas.delete(jaContadas.values().next().value);
  if (!minha && !vendo && !repetida) {
    if (conversa) {
      const marcaram = Boolean(estado.eu?.id) && (dado.mensagem.mencoes || []).some((m) => m.id === estado.eu.id);
      mudarConversa(dado.id_canal, (canal) => ({
        ...canal,
        nao_lidas: (Number(canal.nao_lidas) || 0) + 1,
        mencoes_nao_lidas: (Number(canal.mencoes_nao_lidas) || 0) + (marcaram ? 1 : 0),
      }));
      avisar();
    } else {
      // Conversa que esta aba ainda não conhece (ex.: DM recém-aberta por outra pessoa): antes o +1 se perdia e a bolinha
      // não acendia; agora relê a lista, que já vem com as não lidas contadas pelo servidor (30/11/2026).
      agendarReleitura();
    }
  }
  if (!minha && estado.eu) {
    avisarMensagemChat({
      login: estado.eu.login,
      idMensagem: dado.mensagem.id,
      autor: dado.mensagem.autor_nome,
      nomeConversa: nomeDaConversa(conversa),
      vendo: vendoDeVerdade,
      aoClicar: () => ouvintesMensagem.forEach((fn) => fn({ tipo: 'abrir', id_canal: dado.id_canal })),
    });
  }
  ouvintesMensagem.forEach((fn) => fn(dado));
}

// Operação ativa do seletor (a mesma guardada por modulos/estado.js; o WebSocket não leva cabeçalho, vai na mensagem auth/sync).
function operacaoAtiva(token) {
  try {
    const modulo = JSON.parse(window.sessionStorage.getItem('conecta_modulo_atual') || 'null');
    if (modulo && modulo.token === token && modulo.chave === 'tecnologia') return 'TI'; // Tecnologia: Chat da Unidade da TI
    const salvo = JSON.parse(window.sessionStorage.getItem('conecta_operacao_atual') || 'null');
    return salvo && salvo.token === token ? String(salvo.chave || '') : '';
  } catch {
    return '';
  }
}

function conectar() {
  const { token } = lerSessaoAutenticacao();
  if (!token || typeof WebSocket === 'undefined') {
    iniciarConsulta();
    return;
  }
  try {
    socket = new WebSocket(urlTempoReal('/chat/ws'));
  } catch {
    agendarReconexao();
    return;
  }
  const atual = socket;
  atual.onopen = () => atual.send(JSON.stringify({ tipo: 'auth', token, operacao: operacaoAtiva(token) }));
  atual.onmessage = aoReceber;
  atual.onclose = (evento) => {
    if (socket !== atual) return;
    socket = null;
    clearInterval(timerPing);
    estado.conectado = false;
    avisar();
    if (!iniciado) return;
    // Sem sessão ou sem acesso: não insiste na conexão; a consulta continua (e o login novo reinicia tudo).
    if (evento.code === FECHA_SEM_SESSAO || evento.code === FECHA_LIMITE) {
      iniciarConsulta();
      return;
    }
    if (evento.code === FECHA_SEM_PERMISSAO) {
      // Sem acesso ou Chat desligado na(s) Unidade(s): some o ícone e volta a conferir mais tarde.
      verificarELigar();
      return;
    }
    agendarReconexao();
  };
  clearInterval(timerPing);
  timerPing = setInterval(() => {
    if (semSessao()) return;
    if (atual.readyState === WebSocket.OPEN) atual.send(JSON.stringify({ tipo: 'ping' }));
  }, PING_MS);
}

function agendarReconexao() {
  iniciarConsulta();
  clearTimeout(timerReconectar);
  const espera = Math.min(ESPERA_MAXIMA_MS, 1000 * 2 ** tentativas);
  tentativas += 1;
  timerReconectar = setTimeout(() => {
    timerReconectar = null;
    conectar();
  }, espera);
}

// Trocou de módulo (Tecnologia usa a Unidade da TI): relê os canais e pede ao servidor para recalcular os desta conexão.
if (typeof window !== 'undefined') {
  window.addEventListener('conecta:modulo-alterado', () => {
    if (!iniciado) return;
    recarregarCanais();
    if (socket && socket.readyState === WebSocket.OPEN) {
      socket.send(JSON.stringify({ tipo: 'sync', operacao: operacaoAtiva(lerSessaoAutenticacao().token) }));
    }
  });
}

export function iniciarChat() {
  if (iniciado) return;
  iniciado = true;
  prepararSomChat();
  verificarELigar();
}

// Só abre a conexão em tempo real se a pessoa tem algum canal (a função Chat está ligada em alguma Unidade dela).
async function verificarELigar() {
  clearTimeout(timerRechecar);
  await recarregarCanais();
  if (!iniciado || socket || timerReconectar) return;
  if (estado.canais.length) {
    conectar();
  } else if (!semSessao()) {
    timerRechecar = setTimeout(verificarELigar, RECHECAR_DESLIGADO_MS);
  }
}

export function pararChat() {
  iniciado = false;
  geracao += 1;
  clearTimeout(timerReconectar);
  clearTimeout(timerRechecar);
  clearTimeout(timerReleitura);
  timerReleitura = null;
  leituraEmCurso = null; // leitura da sessão anterior não segura a do próximo login (a resposta dela é descartada)
  lerDeNovo = false;
  clearInterval(timerPing);
  pararConsulta();
  cancelarAvisosChat();
  limparImagensChat();
  jaContadas.clear();
  if (socket) {
    const antigo = socket;
    socket = null;
    antigo.close();
  }
  Object.assign(estado, { canais: [], diretas: [], dmDisponivel: false, icone: 'chat-circle', eu: null, carregado: false, conectado: false, erro: '' });
  avisar();
}

// A tela do chat avisa qual canal está aberto (as mensagens dele não contam como não lidas enquanto a aba está à vista).
export function definirCanalAberto(idCanal) {
  canalAberto = idCanal || null;
  if (canalAberto) zerarNaoLidas(canalAberto);
}

export function zerarNaoLidas(idCanal) {
  if (![...estado.canais, ...estado.diretas].some((canal) => canal.id === idCanal && (canal.nao_lidas || canal.mencoes_nao_lidas))) return;
  mudarConversa(idCanal, (canal) => ({ ...canal, nao_lidas: 0, mencoes_nao_lidas: 0 }));
  avisar();
}

export function aoEventoChat(fn) {
  ouvintesMensagem.add(fn);
  return () => ouvintesMensagem.delete(fn);
}

export function useChatEstado() {
  const [valor, setValor] = useState(() => ({ ...estado, canais: [...estado.canais], diretas: [...estado.diretas] }));
  useEffect(() => {
    ouvintes.add(setValor);
    setValor({ ...estado, canais: [...estado.canais], diretas: [...estado.diretas] });
    return () => ouvintes.delete(setValor);
  }, []);
  return valor;
}

import { gravarPreferenciaChat, lerPreferenciaChat } from './chat-janela.js?v=20261201-chat-r10';

// Avisos de mensagem nova do Chat (aprovado pelo Paulo em 30/11/2026): notificação do navegador + som curto quando a
// mensagem é de outra pessoa e a conversa não está aberta e à vista nesta aba.
// - A permissão do navegador só é pedida por um clique (menu de configurações do chat), nunca ao carregar.
// - Privacidade: a notificação diz só quem mandou e onde ("Nova mensagem de {nome} em {canal}"), nunca o texto.
// - Uma mensagem avisa uma vez só, mesmo com várias abas abertas: as abas anotam no localStorage as mensagens já
//   avisadas (ou já vistas); a aba à vista avisa na hora e as escondidas esperam um instante antes de conferir.
// - Preferências pessoais (por login): conecta:chat:<login>:avisos-notificacao e conecta:chat:<login>:avisos-som.
// - O som é gerado aqui (Web Audio), sem arquivo. O navegador só deixa tocar depois de algum clique/tecla na página.

const PREF_NOTIFICACAO = 'avisos-notificacao';
const PREF_SOM = 'avisos-som';
const PREF_AVISADAS = 'avisos-ultimas';
const GUARDA_IDS = 60;
const ESPERA_ABA_ESCONDIDA_MS = 400;

const avisadasAqui = new Set();
const avisosPendentes = new Set(); // esperas das abas escondidas: pararChat cancela
let audio = null;
let destravarInstalado = false;

const suportaNotificacao = () => typeof window !== 'undefined' && 'Notification' in window;

/** 'indisponivel' | 'default' | 'granted' | 'denied' */
export function permissaoNotificacao() {
  return suportaNotificacao() ? window.Notification.permission : 'indisponivel';
}

export function lerAvisosChat(login) {
  return {
    notificacao: lerPreferenciaChat(login, PREF_NOTIFICACAO, true) !== false,
    som: lerPreferenciaChat(login, PREF_SOM, true) !== false,
  };
}

export function gravarAvisoChat(login, tipo, ligado) {
  gravarPreferenciaChat(login, tipo === 'som' ? PREF_SOM : PREF_NOTIFICACAO, Boolean(ligado));
}

/** Chamar SÓ dentro de um clique: pede a permissão do navegador e já destrava o som. Devolve a permissão final. */
export async function pedirPermissaoNotificacao() {
  destravarSom();
  if (!suportaNotificacao()) return 'indisponivel';
  if (window.Notification.permission !== 'default') return window.Notification.permission;
  try {
    // Navegadores antigos usam callback em vez de Promise.
    const resultado = await new Promise((resolver) => {
      const r = window.Notification.requestPermission(resolver);
      if (r && typeof r.then === 'function') r.then(resolver, () => resolver(window.Notification.permission));
    });
    return resultado || window.Notification.permission;
  } catch {
    return window.Notification.permission;
  }
}

// ─── Som ───
function destravarSom() {
  const Contexto = typeof window !== 'undefined' ? window.AudioContext || window.webkitAudioContext : null;
  if (!Contexto) return;
  try {
    if (!audio) audio = new Contexto();
    if (audio.state === 'suspended') audio.resume().catch(() => {});
  } catch {
    audio = null;
  }
}

/** O navegador só libera áudio depois de um gesto da pessoa: o primeiro clique/tecla na página prepara o som. */
export function prepararSomChat() {
  if (destravarInstalado || typeof document === 'undefined') return;
  destravarInstalado = true;
  // 01/12 (Paulo): sem faixa na conversa; no primeiro clique/tecla o próprio navegador pergunta se pode notificar.
  const uma = () => {
    if (suportaNotificacao() && window.Notification.permission === 'default') pedirPermissaoNotificacao();
    else destravarSom();
    document.removeEventListener('pointerdown', uma, true);
    document.removeEventListener('keydown', uma, true);
  };
  document.addEventListener('pointerdown', uma, true);
  document.addEventListener('keydown', uma, true);
}

/** Dois toques curtos e baixos (~0,3 s). Sem gesto anterior na página o navegador não deixa tocar: fica em silêncio. */
export function tocarSomChat() {
  if (!audio || audio.state !== 'running') return false;
  try {
    const agora = audio.currentTime;
    [[880, 0], [1320, 0.12]].forEach(([frequencia, atraso]) => {
      const osc = audio.createOscillator();
      const volume = audio.createGain();
      osc.type = 'sine';
      osc.frequency.value = frequencia;
      volume.gain.setValueAtTime(0.0001, agora + atraso);
      volume.gain.exponentialRampToValueAtTime(0.08, agora + atraso + 0.02);
      volume.gain.exponentialRampToValueAtTime(0.0001, agora + atraso + 0.16);
      osc.connect(volume).connect(audio.destination);
      osc.start(agora + atraso);
      osc.stop(agora + atraso + 0.18);
    });
    return true;
  } catch {
    return false;
  }
}

// ─── Uma mensagem, um aviso (entre abas) ───
function reivindicar(login, idMensagem) {
  if (avisadasAqui.has(idMensagem)) return false;
  avisadasAqui.add(idMensagem);
  const ids = lerPreferenciaChat(login, PREF_AVISADAS, []);
  const lista = Array.isArray(ids) ? ids : [];
  if (lista.includes(idMensagem)) return false;
  gravarPreferenciaChat(login, PREF_AVISADAS, [...lista, idMensagem].slice(-GUARDA_IDS));
  return true;
}

function mostrarNotificacao(titulo, tag, aoClicar) {
  if (permissaoNotificacao() !== 'granted') return null;
  try {
    // `silent`: o único som é o do Conecta (que a pessoa pode desligar).
    const aviso = new window.Notification(titulo, { tag, silent: true, icon: '/estilos/marca/favicon-180.png' });
    aviso.onclick = (evento) => {
      evento?.preventDefault?.();
      try { window.focus(); } catch { /* alguns navegadores não deixam focar: o clique já traz a aba */ }
      aviso.close();
      aoClicar?.();
    };
    return aviso;
  } catch {
    // Alguns navegadores (Android) só aceitam notificação via service worker: sem aviso, o contador continua valendo.
    return null;
  }
}

/**
 * Mensagem nova chegou pelo tempo real. `vendo` = a conversa está aberta e à vista nesta aba.
 * `nomeConversa` = nome do canal ou "conversa direta". `aoClicar` abre a conversa.
 */
export function avisarMensagemChat({ login, idMensagem, autor, nomeConversa, vendo, aoClicar }) {
  if (!login || !idMensagem) return;
  if (vendo) {
    reivindicar(login, idMensagem); // as outras abas não avisam o que já está na tela
    return;
  }
  const escondida = typeof document !== 'undefined' && document.visibilityState !== 'visible';
  const avisar = () => {
    const prefs = lerAvisosChat(login);
    if (!prefs.notificacao && !prefs.som) return;
    if (!reivindicar(login, idMensagem)) return;
    if (prefs.som) tocarSomChat();
    if (prefs.notificacao) {
      mostrarNotificacao(`Nova mensagem de ${autor || 'alguém'} em ${nomeConversa || 'Chat'}`, `conecta-chat-${idMensagem}`, aoClicar);
    }
  };
  if (!escondida) {
    avisar();
    return;
  }
  const timer = setTimeout(() => {
    avisosPendentes.delete(timer);
    avisar();
  }, ESPERA_ABA_ESCONDIDA_MS + Math.floor(Math.random() * 300));
  avisosPendentes.add(timer);
}

/** Sair/trocar de login: nenhum aviso pendente dispara depois (nem com o nome da pessoa anterior). */
export function cancelarAvisosChat() {
  avisosPendentes.forEach((timer) => clearTimeout(timer));
  avisosPendentes.clear();
}

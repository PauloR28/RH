import { gravarPreferenciaChat, lerPreferenciaChat } from './chat-janela.js?v=20261208-treinamento-provas';

// Avisos de mensagem nova do Chat (aprovado pelo Paulo em 30/11/2026): notificação do navegador + som curto quando a
// mensagem é de outra pessoa e a conversa não está aberta e à vista nesta aba.
// - A permissão do navegador só é pedida por um clique (menu de configurações do chat), nunca ao carregar.
// - Privacidade: a notificação diz só quem mandou e onde ("Nova mensagem de {nome} em {canal}"), nunca o texto.
// - Uma mensagem avisa uma vez só, mesmo com várias abas abertas: as abas anotam no localStorage as mensagens já
//   avisadas (ou já vistas); a aba à vista avisa na hora e as escondidas esperam um instante antes de conferir.
// - Preferências pessoais (por login): conecta:chat:<login>:avisos-notificacao, avisos-som, avisos-som-tipo e avisos-volume.
// - O som é gerado aqui (Web Audio), sem arquivo. O navegador só deixa tocar depois de algum clique/tecla na página.

const PREF_NOTIFICACAO = 'avisos-notificacao';
const PREF_SOM = 'avisos-som';
const PREF_SOM_TIPO = 'avisos-som-tipo';
const PREF_VOLUME = 'avisos-volume';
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

// Toques curtos (01/12/2026), todos sintetizados aqui. Nota: f = frequência inicial, ate = frequência final (desliza),
// t = início (s), d = duração (s), onda = forma, g = peso relativo. "Duplo" é o som que já existia (fica como padrão).
const SONS = {
  gota: { nome: 'Gota', notas: [{ f: 1400, ate: 620, t: 0, d: 0.16, onda: 'sine', g: 1 }] },
  sino: { nome: 'Sino', notas: [{ f: 1046, t: 0, d: 0.45, onda: 'sine', g: 1 }, { f: 2093, t: 0, d: 0.3, onda: 'sine', g: 0.35 }] },
  pop: { nome: 'Pop', notas: [{ f: 520, ate: 180, t: 0, d: 0.09, onda: 'triangle', g: 1.3 }] },
  duplo: { nome: 'Duplo', notas: [{ f: 880, t: 0, d: 0.16, onda: 'sine', g: 1 }, { f: 1320, t: 0.12, d: 0.16, onda: 'sine', g: 1 }] },
  suave: { nome: 'Suave', notas: [{ f: 660, t: 0, d: 0.38, onda: 'triangle', g: 0.8, ataque: 0.06 }] },
};
export const SOM_PADRAO = 'duplo';
export const VOLUME_PADRAO = 70;
export const OPCOES_SOM_CHAT = Object.entries(SONS).map(([valor, som]) => ({ valor, nome: som.nome }));
// Pico até 0,9 em 100% (antes 0,08: baixo demais, Paulo 01/12). Curva quadrática (o ouvido não é linear):
// 70% ≈ 0,44, confortável; 100% bem audível. Um compressor na saída segura picos somados sem distorcer.
const PICO_MAXIMO = 0.9;
const picoDoVolume = (volume) => PICO_MAXIMO * (volume / 100) ** 2;
let saida = null;
function saidaDoSom() {
  if (saida && saida.context === audio) return saida;
  try {
    const comp = audio.createDynamicsCompressor();
    comp.threshold.value = -10;
    comp.knee.value = 6;
    comp.ratio.value = 4;
    comp.attack.value = 0.003;
    comp.release.value = 0.15;
    comp.connect(audio.destination);
    saida = comp;
  } catch {
    saida = audio.destination;
  }
  return saida;
}

/** Som escolhido e volume (0–100) da pessoa. */
export function lerSomChat(login) {
  const tipo = lerPreferenciaChat(login, PREF_SOM_TIPO, SOM_PADRAO);
  const volume = Number(lerPreferenciaChat(login, PREF_VOLUME, VOLUME_PADRAO));
  return {
    tipo: SONS[tipo] ? tipo : SOM_PADRAO,
    volume: Number.isFinite(volume) ? Math.min(100, Math.max(0, Math.round(volume))) : VOLUME_PADRAO,
  };
}

export function gravarSomChat(login, { tipo, volume } = {}) {
  if (tipo !== undefined && SONS[tipo]) gravarPreferenciaChat(login, PREF_SOM_TIPO, tipo);
  if (volume !== undefined) gravarPreferenciaChat(login, PREF_VOLUME, Math.min(100, Math.max(0, Math.round(Number(volume) || 0))));
}

function tocarNotas(tipo, volume) {
  const som = SONS[tipo] || SONS[SOM_PADRAO];
  const pico = picoDoVolume(volume);
  const destino = saidaDoSom();
  if (!(pico > 0)) return true; // volume 0: silêncio escolhido pela pessoa
  const agora = audio.currentTime;
  som.notas.forEach(({ f, ate, t, d, onda, g = 1, ataque = 0.02 }) => {
    const osc = audio.createOscillator();
    const ganho = audio.createGain();
    osc.type = onda;
    osc.frequency.setValueAtTime(f, agora + t);
    if (ate) osc.frequency.exponentialRampToValueAtTime(ate, agora + t + d);
    ganho.gain.setValueAtTime(0.0001, agora + t);
    ganho.gain.exponentialRampToValueAtTime(Math.max(0.0002, pico * g), agora + t + ataque);
    ganho.gain.exponentialRampToValueAtTime(0.0001, agora + t + d);
    osc.connect(ganho).connect(destino);
    osc.start(agora + t);
    osc.stop(agora + t + d + 0.02);
  });
  return true;
}

/** Toque curto escolhido pela pessoa. Sem gesto anterior na página o navegador não deixa tocar: fica em silêncio. */
export function tocarSomChat(login) {
  if (!audio || audio.state !== 'running') return false;
  try {
    const { tipo, volume } = lerSomChat(login);
    return tocarNotas(tipo, volume);
  } catch {
    return false;
  }
}

/** Botão "Ouvir" (dentro do clique): destrava o áudio e toca o som/volume em teste, sem gravar nada. */
export function ouvirSomChat(tipo, volume) {
  destravarSom();
  if (!audio) return;
  const tocar = () => {
    try { tocarNotas(tipo, volume); } catch { /* sem áudio: nada a fazer */ }
  };
  if (audio.state === 'running') tocar();
  else audio.resume().then(tocar).catch(() => {});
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
    if (prefs.som) tocarSomChat(login);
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

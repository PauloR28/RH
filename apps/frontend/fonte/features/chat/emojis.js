import { html, useEffect, useMemo, useRef, useState } from '../../infraestrutura-react.js';
import { Ic } from '../../ui/components/ds.js?v=20261214-abas-escalas';

// Biblioteca de emojis do Chat (Etapa 5b). Lista curta e curada para o trabalho em call center, por categoria, com
// palavras de busca em português. O emoji é só texto (Unicode): vai na mensagem como qualquer letra, sem arquivo nem servidor.

export const CATEGORIAS = [
  { id: 'rostos', rotulo: 'Rostos', icone: 'smiley', itens: [
    ['😀', 'feliz sorriso alegre'], ['😁', 'sorriso animado'], ['😂', 'rindo risada chorando de rir'], ['🙂', 'sorrisinho ok'], ['😊', 'feliz corado'],
    ['😉', 'piscada'], ['😍', 'apaixonado amei'], ['🥰', 'carinho amor'], ['😘', 'beijo'], ['😎', 'legal oculos'], ['🤩', 'uau incrivel'],
    ['🤔', 'pensando duvida'], ['😅', 'aliviado suor'], ['😬', 'tenso constrangido'], ['😮', 'surpreso'], ['😢', 'triste chorando'], ['😭', 'chorando muito'],
    ['😴', 'sono cansado'], ['🙃', 'ironia'], ['😡', 'bravo raiva'], ['🤯', 'mente explodindo'], ['🥳', 'festa comemorar'], ['🤗', 'abraco'],
    ['🙄', 'revirando olhos'], ['😐', 'neutro serio'], ['😕', 'confuso'], ['🥲', 'emocionado'], ['🤒', 'doente'], ['😷', 'mascara'],
  ] },
  { id: 'gestos', rotulo: 'Gestos', icone: 'thumbs-up', itens: [
    ['👍', 'joia positivo ok curtir'], ['👎', 'negativo nao curti'], ['👏', 'palmas parabens'], ['🙌', 'maos para cima comemorar'], ['🙏', 'obrigado por favor'],
    ['🤝', 'acordo parceria'], ['👋', 'oi tchau ola'], ['✌️', 'paz vitoria'], ['🤞', 'dedos cruzados torcer'], ['👌', 'perfeito ok'], ['💪', 'forca'],
    ['☝️', 'atencao um'], ['👀', 'olhando ver'], ['🫡', 'continencia ordem'], ['🤷', 'nao sei'], ['🙋', 'levantando a mao'], ['🤦', 'facepalm erro'],
    ['✍️', 'escrevendo anotar'], ['🫶', 'coracao maos carinho'],
  ] },
  { id: 'trabalho', rotulo: 'Trabalho', icone: 'briefcase', itens: [
    ['💻', 'computador sistema'], ['🖥️', 'monitor tela'], ['🎧', 'fone atendimento'], ['📞', 'telefone ligacao'], ['☎️', 'telefone'], ['📱', 'celular whatsapp'],
    ['📧', 'email'], ['💬', 'mensagem chat'], ['📋', 'lista prancheta'], ['📝', 'anotacao'], ['📅', 'calendario escala data'], ['⏰', 'alarme hora horario'],
    ['⌛', 'tempo espera'], ['📊', 'grafico indicador'], ['📈', 'crescimento meta'], ['📉', 'queda'], ['🎯', 'meta alvo'], ['🏆', 'trofeu campeao'],
    ['🥇', 'primeiro lugar'], ['📌', 'fixar importante'], ['📎', 'anexo'], ['🔒', 'seguro fechado'], ['🔑', 'acesso senha'], ['🛠️', 'ferramenta ajuste'],
    ['⚙️', 'configuracao'], ['🔔', 'aviso notificacao'], ['📢', 'comunicado anuncio'], ['🧾', 'comprovante'],
  ] },
  { id: 'simbolos', rotulo: 'Símbolos', icone: 'check-circle', itens: [
    ['✅', 'feito ok concluido certo'], ['❌', 'erro nao errado'], ['⚠️', 'atencao cuidado alerta'], ['❗', 'importante'], ['❓', 'duvida pergunta'], ['🚨', 'urgente alerta'],
    ['🔴', 'vermelho'], ['🟡', 'amarelo'], ['🟢', 'verde'], ['🔵', 'azul'], ['➡️', 'seta direita'], ['⬆️', 'seta cima'], ['🔁', 'repetir troca'],
    ['🔄', 'atualizar trocar'], ['➕', 'mais adicionar'], ['➖', 'menos'], ['💯', 'cem perfeito'], ['✨', 'brilho novo'], ['🔥', 'fogo top'], ['⭐', 'estrela'],
    ['❤️', 'coracao amor'], ['💙', 'coracao azul'], ['💚', 'coracao verde'], ['💡', 'ideia'],
  ] },
  { id: 'dia', rotulo: 'Dia a dia', icone: 'sun', itens: [
    ['☕', 'cafe pausa'], ['🍽️', 'almoco refeicao'], ['🍕', 'pizza'], ['🍰', 'bolo aniversario'], ['🎂', 'aniversario bolo'], ['🎉', 'festa parabens comemorar'],
    ['🎁', 'presente'], ['🌞', 'sol bom dia'], ['🌙', 'lua boa noite'], ['🌧️', 'chuva'], ['🚗', 'carro'], ['🚌', 'onibus transporte'], ['🏠', 'casa home office'],
    ['🏥', 'hospital atestado'], ['🌴', 'ferias descanso'], ['😴', 'folga sono'], ['🍀', 'sorte'], ['🐶', 'cachorro'], ['🐱', 'gato'], ['⚽', 'futebol'],
  ] },
];

const semAcento = (t) => String(t || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();

/** Emojis que combinam com o texto digitado (busca por palavra, sem acento). */
export function buscarEmojis(termo) {
  const t = semAcento(termo).trim();
  if (!t) return [];
  const vistos = new Set();
  const achados = [];
  CATEGORIAS.forEach((c) => c.itens.forEach(([e, palavras]) => {
    if (!vistos.has(e) && semAcento(palavras).includes(t)) { vistos.add(e); achados.push(e); }
  }));
  return achados;
}

const CHAVE_RECENTES = 'conecta.chat.emojis.recentes';
const MAX_RECENTES = 16;
/** Últimos emojis usados neste navegador (só o que a pessoa escolheu; nada vai ao servidor). */
export function emojisRecentes() {
  try { const l = JSON.parse(window.localStorage.getItem(CHAVE_RECENTES) || '[]'); return Array.isArray(l) ? l.filter((x) => typeof x === 'string').slice(0, MAX_RECENTES) : []; } catch { return []; }
}
export function lembrarEmoji(emoji) {
  try { window.localStorage.setItem(CHAVE_RECENTES, JSON.stringify([emoji, ...emojisRecentes().filter((x) => x !== emoji)].slice(0, MAX_RECENTES))); } catch { /* sem armazenamento: segue sem recentes */ }
}

/** Botão "Emoji" + janelinha (amostra aprovada em 13/12/2026). A janelinha fica aberta para escolher vários; Esc ou clique fora fecha. */
export function SeletorEmoji({ aoEscolher, desabilitado = false }) {
  const [aberto, setAberto] = useState(false);
  const [aba, setAba] = useState('');
  const [busca, setBusca] = useState('');
  const [recentes, setRecentes] = useState([]);
  const raiz = useRef(null);
  useEffect(() => {
    if (!aberto) return undefined;
    const lista = emojisRecentes();
    setRecentes(lista);
    setBusca('');
    setAba(lista.length ? 'rec' : CATEGORIAS[0].id);
    const fora = (e) => { if (raiz.current && !raiz.current.contains(e.target)) setAberto(false); };
    const tecla = (e) => { if (e.key === 'Escape') { e.stopPropagation(); setAberto(false); } };
    document.addEventListener('mousedown', fora);
    document.addEventListener('keydown', tecla, true);
    return () => { document.removeEventListener('mousedown', fora); document.removeEventListener('keydown', tecla, true); };
  }, [aberto]);
  const achados = useMemo(() => buscarEmojis(busca), [busca]);
  const escolher = (e) => { lembrarEmoji(e); setRecentes(emojisRecentes()); aoEscolher(e); };
  const categoria = CATEGORIAS.find((c) => c.id === aba);
  const lista = busca.trim() ? achados : aba === 'rec' ? recentes : (categoria?.itens || []).map(([e]) => e);
  const titulo = busca.trim() ? 'Resultado' : aba === 'rec' ? 'Recentes' : categoria?.rotulo || '';
  const abas = [['rec', 'clock', 'Recentes'], ...CATEGORIAS.map((c) => [c.id, c.icone, c.rotulo])];
  return html`<span class="c-chat-emoji" ref=${raiz}>
    <button type="button" class="c-botao c-botao--secundario c-botao--compacto" aria-haspopup="dialog" aria-expanded=${aberto ? 'true' : 'false'}
      disabled=${desabilitado || null} onClick=${() => setAberto(!aberto)}><${Ic} nome="smiley" />Emoji</button>
    ${aberto
      ? html`<div class="c-menu c-chat-emoji-painel" role="dialog" aria-label="Emojis">
          <label class="c-com-icone c-busca"><${Ic} nome="magnifying-glass" />
            <input class="c-entrada c-entrada--compacta" type="search" placeholder="Buscar emoji (ex.: café, ok, atenção)" aria-label="Buscar emoji"
              value=${busca} onInput=${(e) => setBusca(e.target.value)} autoFocus /></label>
          <div class="c-abas" role="tablist">${abas.map(([id, ic, r]) => html`<button key=${id} type="button" class="c-aba" role="tab" title=${r} aria-label=${r}
            aria-selected=${!busca.trim() && aba === id ? 'true' : 'false'} onClick=${() => { setBusca(''); setAba(id); }}><${Ic} nome=${ic} /></button>`)}</div>
          <div class="c-ajuda c-chat-emoji-titulo">${titulo}</div>
          <div class="c-chat-emoji-grade">${lista.length
    ? lista.map((e) => html`<button key=${e} type="button" class="c-chat-emoji-item" aria-label=${`Emoji ${e}`} onClick=${() => escolher(e)}>${e}</button>`)
    : html`<span class="c-ajuda">${busca.trim() ? 'Nenhum emoji com essa palavra.' : 'Os emojis que você usar aparecem aqui.'}</span>`}</div>
        </div>`
      : null}
  </span>`;
}

import { html, useEffect, useRef, useState } from '../../infraestrutura-react.js';
import { Ic } from '../../ui/components/ds.js?v=20261214-abas-escalas';
import { AvatarChat } from './avatar.js?v=20261214-abas-escalas';
import { aoEventoChat, recarregarCanais, totalNaoLidas, useChatEstado } from '../../shared/chat-tempo-real.js?v=20261214-abas-escalas';
import {
  abrirNaJanela,
  fecharJanela,
  gravarPreferenciaChat,
  lerPreferenciaChat,
  minimizarJanela,
  restaurarJanela,
  useJanelaChat,
} from '../../shared/chat-janela.js?v=20261214-abas-escalas';
import { Conversa } from './index.js?v=20261214-abas-escalas';
import { NovaConversa } from './diretas.js?v=20261214-abas-escalas';
import { ConfigurarCanal } from './configurar.js?v=20261214-abas-escalas';

// Chat fora da tela cheia (amostra aprovada pelo Paulo em 27/11/2026):
// - lista lateral fixa de conversas à esquerda das telas (264 px aberta / 56 px recolhida, preferência de cada pessoa);
// - janela flutuante, não modal, no canto inferior direito, com as conversas em abas; minimizada vira um botão redondo.
// Quem monta este componente (aplicacao-raiz.js) só o faz para quem tem `chat.usar` e algum canal ligado (mesma regra do
// ícone do topo) e fora da tela cheia do chat. A conversa reaproveita `Conversa` da tela cheia (envio, curtir, tempo real).

const LARGURA_MIN = 360;
const ALTURA_MIN = 360;
const MARGEM = 32;

const contador = (n) => (n > 99 ? '99+' : n);
const zoomDaPagina = () => {
  const valor = parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--c-zoom'));
  return Number.isFinite(valor) && valor > 0 ? valor : 1;
};

function ItemConversa({ conversa, atual, curto, aoEscolher }) {
  const direta = conversa.tipo === 'direta';
  const nome = direta ? conversa.nome : conversa.unidade_nome && conversa.unidade_nome !== conversa.nome ? `${conversa.nome} · ${conversa.unidade_nome}` : conversa.nome;
  const naoLidas = Number(conversa.nao_lidas) || 0;
  return html`<button type="button" class="c-chat-item" aria-current=${atual ? 'true' : null} title=${nome}
    aria-label=${naoLidas ? `${nome}, ${naoLidas} não lidas` : nome} onClick=${() => aoEscolher(conversa.id)}>
    ${direta
      ? html`<${AvatarChat} avatar=${conversa.pessoa?.avatar} iniciais=${conversa.pessoa?.iniciais} />`
      : html`<${Ic} nome=${conversa.tipo === 'comunicados' ? 'megaphone' : 'chat-text'} />`}
    ${curto ? null : html`<span class="c-chat-item-nome">${conversa.nome}</span>`}
    ${naoLidas ? html`<span class="c-chat-nao-lidas" aria-hidden="true">${contador(naoLidas)}</span>` : null}
  </button>`;
}

// A lista fica presa logo abaixo do topo. Em telas cuja rolagem é do documento, o topo (sticky) sobe junto com a página
// (o body com overflow-x: hidden vira contêiner de rolagem e o sticky não segura) e abria um vão em cima da lista.
// Correção local do chat (30/11/2026): a lista acompanha a borda de baixo do topo (0 quando ele sai da tela).
// Mede de novo ao rolar, ao mudar o tamanho da janela e a cada troca de tela (o topo é outro elemento e a tela nova pode
// carregar depois). Sem topo visível, volta ao valor fixo (--altura-topo).
function useTopoDaLista(caixa, tela) {
  useEffect(() => {
    let quadro = 0;
    const medir = () => {
      quadro = 0;
      const el = caixa.current;
      if (!el) return;
      const topo = [...document.querySelectorAll('.c-topo')].find((t) => t.getBoundingClientRect().height > 0);
      if (!topo) { el.style.removeProperty('--chat-fixa-topo'); return; }
      const fundo = Math.max(0, topo.getBoundingClientRect().bottom) / zoomDaPagina();
      el.style.setProperty('--chat-fixa-topo', `${Math.round(fundo)}px`);
    };
    const pedir = () => { if (!quadro) quadro = requestAnimationFrame(medir); };
    pedir();
    const depois = setTimeout(pedir, 400);
    window.addEventListener('scroll', pedir, { passive: true, capture: true });
    window.addEventListener('resize', pedir, { passive: true });
    return () => {
      clearTimeout(depois);
      if (quadro) cancelAnimationFrame(quadro);
      window.removeEventListener('scroll', pedir, { capture: true });
      window.removeEventListener('resize', pedir);
    };
  }, [tela]);
}

// Sem preferência salva, a lista começa recolhida (56 px) abaixo de 1440 px de largura para não tirar espaço das telas;
// acima disso, aberta. Quem abre/recolhe manualmente grava a preferência, que passa a valer (01/12/2026).
const LARGURA_LISTA_ABERTA = 1440;
const listaAbertaPorPadrao = () => (window.innerWidth >= LARGURA_LISTA_ABERTA ? 'aberta' : 'recolhida');
const lerListaAberta = (login) => lerPreferenciaChat(login, 'lista', listaAbertaPorPadrao()) !== 'recolhida';

function ListaFixa({ chat, login, atual, tela, aoNovaConversa, aoNovoCanal }) {
  const [aberta, setAberta] = useState(() => lerListaAberta(login));
  const [filtro, setFiltro] = useState('');
  const caixa = useRef(null);
  useTopoDaLista(caixa, tela);
  useEffect(() => {
    setAberta(lerListaAberta(login));
  }, [login]);
  const alternar = () => {
    const nova = !aberta;
    setAberta(nova);
    gravarPreferenciaChat(login, 'lista', nova ? 'aberta' : 'recolhida');
  };
  const termo = aberta ? filtro.trim().toLowerCase() : '';
  const filtrar = (lista) => (termo ? lista.filter((c) => String(c.nome || '').toLowerCase().includes(termo)) : lista);
  const canais = filtrar(chat.canais);
  const diretas = chat.dmDisponivel ? filtrar(chat.diretas) : [];
  const item = (c) => html`<${ItemConversa} key=${c.id} conversa=${c} atual=${c.id === atual} curto=${!aberta} aoEscolher=${abrirNaJanela} />`;
  // Aberta: cada grupo (Canais, Mensagens diretas) num bloco com fundo (30/11/2026). Recolhida: só os ícones, sem bloco.
  const grupo = (lista) => (aberta ? html`<div class="c-chat-grupo-caixa">${lista.map(item)}</div>` : lista.map(item));
  return html`<aside class=${`c-chat-fixa${aberta ? '' : ' c-chat-fixa--recolhida'}`} aria-label="Conversas" ref=${caixa}>
    <div class="c-chat-lado-cab c-chat-fixa-cab">
      ${aberta ? html`<b>Conversas</b>` : null}
      ${aberta && (aoNovaConversa || aoNovoCanal)
        ? html`<span class="c-chat-fixa-acoes">
            ${aoNovoCanal
              ? html`<button type="button" class="c-botao c-botao--texto c-botao--icone c-botao--compacto" onClick=${aoNovoCanal}
                  title="Novo canal" aria-label="Novo canal"><${Ic} nome="list-plus" /></button>`
              : null}
            ${aoNovaConversa
              ? html`<button type="button" class="c-botao c-botao--texto c-botao--icone c-botao--compacto" onClick=${aoNovaConversa}
                  title="Nova conversa" aria-label="Nova conversa"><${Ic} nome="plus" /></button>`
              : null}
          </span>`
        : null}
      <button type="button" class="c-botao c-botao--texto c-botao--icone c-botao--compacto" onClick=${alternar} aria-expanded=${aberta ? 'true' : 'false'}
        title=${aberta ? 'Recolher a lista' : 'Abrir a lista'} aria-label=${aberta ? 'Recolher a lista de conversas' : 'Abrir a lista de conversas'}>
        <${Ic} nome=${aberta ? 'caret-left' : 'caret-right'} /></button>
    </div>
    ${aberta
      ? html`<div class="c-chat-fixa-busca"><label class="c-busca c-com-icone"><${Ic} nome="magnifying-glass" />
          <input type="search" class="c-entrada c-entrada--compacta" placeholder="Buscar conversa" aria-label="Buscar conversa" value=${filtro}
            onInput=${(e) => setFiltro(e.target.value)} onKeyDown=${(e) => { if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); setFiltro(''); } }} /></label></div>`
      : null}
    <div class="c-chat-lado-corpo">
      ${aberta && canais.length ? html`<p class="c-chat-grupo">Canais</p>` : null}
      ${canais.length ? grupo(canais) : null}
      ${aberta && diretas.length ? html`<p class="c-chat-grupo">Mensagens diretas</p>` : null}
      ${diretas.length ? grupo(diretas) : null}
      ${aberta && termo && !canais.length && !diretas.length ? html`<p class="c-chat-grupo">Nenhuma conversa encontrada.</p>` : null}
    </div>
  </aside>`;
}

function JanelaFlutuante({ chat, login, janela, controlador, aoNovaConversa }) {
  const conversas = [...chat.canais, ...(chat.dmDisponivel ? chat.diretas : [])];
  const canal = conversas.find((c) => c.id === janela.canal) || chat.canais[0] || null;
  const [tamanho, setTamanho] = useState(() => lerPreferenciaChat(login, 'janela', null));
  const caixa = useRef(null);
  const botao = useRef(null);
  const focarBotao = useRef(false);
  useEffect(() => {
    setTamanho(lerPreferenciaChat(login, 'janela', null));
  }, [login]);
  // Minimizou pelo Esc: o foco vai para o botão redondo (não se perde na página). Abrir não puxa o foco para o campo.
  useEffect(() => {
    if (janela.modo === 'minimizada' && focarBotao.current) {
      focarBotao.current = false;
      botao.current?.focus();
    }
  }, [janela.modo]);

  if (!canal) return null;
  const total = totalNaoLidas();
  if (janela.modo === 'minimizada') {
    const rotulo = total ? `Abrir o chat, ${total} ${total === 1 ? 'mensagem não lida' : 'mensagens não lidas'}` : 'Abrir o chat';
    return html`<button type="button" ref=${botao} class="c-chat-flutua-botao" title=${rotulo} aria-label=${rotulo}
      onClick=${() => (janela.canal ? restaurarJanela() : abrirNaJanela(canal.id))}>
      <${Ic} nome="chat-circle" />
      ${total ? html`<span class="c-chat-nao-lidas" aria-hidden="true">${contador(total)}</span>` : null}
    </button>`;
  }

  // Alça no canto superior esquerdo: a janela está presa no canto inferior direito, então puxar para cima/esquerda aumenta.
  const redimensionar = (evento) => {
    if (evento.button !== 0 || !caixa.current) return;
    evento.preventDefault();
    const zoom = zoomDaPagina();
    const inicio = { x: evento.clientX, y: evento.clientY, w: caixa.current.offsetWidth, h: caixa.current.offsetHeight };
    const maxW = window.innerWidth / zoom - MARGEM;
    const maxH = window.innerHeight / zoom - 56 - MARGEM;
    let ultimo = null;
    const mover = (e) => {
      const w = Math.round(Math.min(maxW, Math.max(LARGURA_MIN, inicio.w + (inicio.x - e.clientX) / zoom)));
      const h = Math.round(Math.min(maxH, Math.max(ALTURA_MIN, inicio.h + (inicio.y - e.clientY) / zoom)));
      ultimo = { w, h };
      setTamanho(ultimo);
    };
    const soltar = () => {
      window.removeEventListener('pointermove', mover);
      window.removeEventListener('pointerup', soltar);
      if (ultimo) gravarPreferenciaChat(login, 'janela', ultimo);
    };
    window.addEventListener('pointermove', mover);
    window.addEventListener('pointerup', soltar);
  };
  const aoTeclar = (evento) => {
    if (evento.key !== 'Escape' || evento.defaultPrevented) return;
    // Janelas do DS abertas por cima (Quem leu etc.) cuidam do próprio Esc.
    if (evento.target?.closest?.('dialog, .c-janela')) return;
    evento.preventDefault();
    focarBotao.current = true;
    minimizarJanela();
  };
  const telaCheia = () => {
    minimizarJanela();
    controlador?.irParaTelaProtegida?.('screen-chat');
  };
  const estilo = tamanho?.w && tamanho?.h ? { width: `${tamanho.w}px`, height: `${tamanho.h}px` } : null;
  const acoes = html`
    ${aoNovaConversa
      ? html`<button type="button" class="c-botao c-botao--texto c-botao--icone c-botao--compacto" title="Nova conversa" aria-label="Nova conversa"
          onClick=${aoNovaConversa}><${Ic} nome="plus" /></button>`
      : null}
    <button type="button" class="c-botao c-botao--texto c-botao--icone c-botao--compacto" title="Abrir em tela cheia" aria-label="Abrir em tela cheia"
      onClick=${telaCheia}><${Ic} nome="arrow-square-out" /></button>
    <button type="button" class="c-botao c-botao--texto c-botao--icone c-botao--compacto" title="Minimizar" aria-label="Minimizar o chat"
      onClick=${() => { focarBotao.current = true; minimizarJanela(); }}><${Ic} nome="caret-down" /></button>
    <button type="button" class="c-botao c-botao--texto c-botao--icone c-botao--compacto" title="Fechar (o botão redondo continua)"
      aria-label="Fechar a conversa" onClick=${() => { focarBotao.current = true; fecharJanela(); }}><${Ic} nome="x" /></button>`;
  return html`<section class="c-chat-flutua" role="dialog" aria-modal="false" aria-label=${`Chat: ${canal.nome}`} ref=${caixa} style=${estilo} tabIndex="-1"
    onKeyDown=${aoTeclar}>
    <span class="c-chat-flutua-alca" title="Arraste para redimensionar" aria-hidden="true" onPointerDown=${redimensionar}></span>
    <nav class="c-chat-flutua-abas" aria-label="Conversas">
      ${conversas.map((c) => html`<${ItemConversa} key=${c.id} conversa=${c} atual=${c.id === canal.id} curto=${true} aoEscolher=${abrirNaJanela} />`)}
    </nav>
    <${Conversa} key=${canal.id} canal=${canal} eu=${chat.eu} variante="janela" acoes=${acoes} />
  </section>`;
}

export function ChatFlutuante({ controlador, tela = '' }) {
  const chat = useChatEstado();
  const janela = useJanelaChat();
  const login = chat.eu?.login || controlador?.estado?.usuarioAutenticado || '';
  const [novaConversa, setNovaConversa] = useState(false);
  const [criandoCanal, setCriandoCanal] = useState(false);
  // Clique na notificação do navegador: abre a conversa na janela flutuante.
  useEffect(() => aoEventoChat((evento) => { if (evento.tipo === 'abrir') abrirNaJanela(evento.id_canal); }), []);
  if (!chat.canais.length) return null;
  // "Nova conversa" (01/12/2026): o mesmo seletor de pessoa da tela cheia, só quando a regra de conversa direta permite.
  // Escolhida a pessoa, a conversa abre na janela flutuante.
  const abrirNova = chat.dmDisponivel ? () => setNovaConversa(true) : null;
  const aoAbrirConversa = async (dm) => {
    setNovaConversa(false);
    await recarregarCanais();
    abrirNaJanela(dm.id);
  };
  // "Novo canal": abre a janela de canal aqui mesmo; criado, o canal abre na janela flutuante.
  const podeCriar = ['chat.canais.criar', 'chat.administrar'].some((p) => controlador?.possuiPermissao?.(p));
  const novoCanal = podeCriar ? () => setCriandoCanal(true) : null;
  return html`
    <${ListaFixa} chat=${chat} login=${login} atual=${janela.canal ?? chat.canais[0]?.id ?? null} tela=${tela}
      aoNovaConversa=${abrirNova} aoNovoCanal=${novoCanal} />
    <${JanelaFlutuante} chat=${chat} login=${login} janela=${janela} controlador=${controlador} aoNovaConversa=${abrirNova} />
    ${novaConversa ? html`<${NovaConversa} aoFechar=${() => setNovaConversa(false)} aoAbrir=${aoAbrirConversa} />` : null}
    ${criandoCanal
      ? html`<${ConfigurarCanal} unidadeInicial=${chat.canais[0]?.unidade || ''} aoFechar=${() => setCriandoCanal(false)}
          aoSalvar=${async (salvo) => { setCriandoCanal(false); await recarregarCanais(); abrirNaJanela(salvo.id); }} />`
      : null}
  `;
}

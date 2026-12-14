import { html, useEffect, useMemo, useRef, useState } from '../../infraestrutura-react.js';
import { createPortal } from '../../../vendor/react-dom@18.3.1.mjs';
import { PainelRh } from '../../ui/componentes-compartilhados.js';
import { Estado, Esqueleto, Faixa, Ic, Janela } from '../../ui/components/ds.js?v=20261214-abas-escalas';
import {
  curtirMensagemChat,
  descurtirMensagemChat,
  editarMensagemChat,
  enviarAnexoChat,
  enviarMensagemChat,
  listarMensagensChat,
  buscarMensagensChat,
  listarMensagensEmVoltaChat,
  marcarLidoChat,
} from '../../services/api/chat.js?v=20261214-abas-escalas';
import { ResultadosBusca } from './busca.js?v=20261214-abas-escalas';
import { NovaConversa } from './diretas.js?v=20261214-abas-escalas';
import { ConfigurarCanal } from './configurar.js?v=20261214-abas-escalas';
import { QuemLeu } from './leitura.js?v=20261214-abas-escalas';
import { AvatarChat } from './avatar.js?v=20261214-abas-escalas';
import { MenuMencao, arrobaNoCursor, comMarcacoes, filtrarMarcaveis, idsMarcados, useMarcaveis } from './mencoes.js?v=20261214-abas-escalas';
import { SeletorEmoji } from './emojis.js?v=20261214-abas-escalas';
import { ACEITA, AnexoNaMensagem, MiniaturaImagem, abrirAnexo, ehImagemLiberada, erroDoArquivo, tamanhoLegivel } from './anexos.js?v=20261214-abas-escalas';
import { aoEventoChat, definirCanalAberto, iniciarChat, recarregarCanais, useChatEstado, zerarNaoLidas } from '../../shared/chat-tempo-real.js?v=20261214-abas-escalas';
import { conversaDaJanela } from '../../shared/chat-janela.js?v=20261214-abas-escalas';

// Chat interno (amostras aprovadas pelo Paulo em 13/11/2026): tela cheia com a faixa de canais à esquerda e a conversa à
// direita. Etapa 2: canais configurados por Unidade (quem vê, quem envia, anexos), canal só-leitura, responder com
// citação e editar a própria mensagem por 15 minutos. Quem vê e quem escreve é decidido no servidor; aqui só desenhamos.

const LIMITE = 4000;
const AVISO_LIMITE = 3500;
const PERTO_DO_FIM_PX = 120;

const horaLocal = (iso) => (iso ? new Date(iso).toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' }) : '');
const diaLocal = (iso) => (iso ? new Date(iso).toDateString() : '');

function rotuloDia(iso) {
  const data = new Date(iso);
  const hoje = new Date();
  const ontem = new Date();
  ontem.setDate(hoje.getDate() - 1);
  if (data.toDateString() === hoje.toDateString()) return 'Hoje';
  if (data.toDateString() === ontem.toDateString()) return 'Ontem';
  return data.toLocaleDateString('pt-BR', { day: 'numeric', month: 'long', ...(data.getFullYear() !== hoje.getFullYear() ? { year: 'numeric' } : {}) });
}

// "Só Supervisor e Gestor enviam" / "Só Supervisor, Gestor e Qualidade enviam".
function frase(nomes) {
  if (nomes.length <= 1) return nomes.join('');
  return `${nomes.slice(0, -1).join(', ')} e ${nomes[nomes.length - 1]}`;
}

const dentroDoPrazo = (mensagem, agora) => Boolean(mensagem.pode_editar_ate) && agora < Date.parse(mensagem.pode_editar_ate);

function juntar(atuais, novas) {
  const porId = new Map(atuais.map((m) => [m.id, m]));
  novas.forEach((m) => porId.set(m.id, m));
  return [...porId.values()].sort((a, b) => a.id - b.id);
}

// Termo da busca dentro da conversa marcado no texto (sem maiúscula/acento, como o servidor). O texto entra como texto
// (o htm escapa), nunca como HTML. Se a normalização mudar o tamanho do texto, não marca (só acontece fora do português).
const semAcento = (texto) => texto.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
export function marcarTermo(texto, termo) {
  if (!texto || !termo) return texto;
  const alvo = semAcento(termo);
  const base = semAcento(texto);
  if (!alvo || base.length !== texto.length) return texto;
  const partes = [];
  let pos = 0;
  let achou = base.indexOf(alvo);
  while (achou !== -1) {
    if (achou > pos) partes.push(texto.slice(pos, achou));
    partes.push(html`<mark key=${`a${achou}`} class="c-chat-achado">${texto.slice(achou, achou + alvo.length)}</mark>`);
    pos = achou + alvo.length;
    achou = base.indexOf(alvo, pos);
  }
  if (!partes.length) return texto;
  if (pos < texto.length) partes.push(texto.slice(pos));
  return partes;
}

// Clique no balão abre a conversa inteira num modal (30/11/2026); botões, links, citação e miniatura dentro dele não abrem.
const ALVO_INTERNO = 'button, a, input, textarea, select, label, [role="button"], .c-chat-miniatura';

export function Mensagem({ mensagem, minha, aoResponder, podeResponder, podeEditar, aoEditar, aoIrPara, aoAbrirAnexo, pendente = false, aoCurtir, aoQuemLeu = null, destaque = false, termo = '', euId = null,
  aoAbrirConversa = null }) {
  const total = Number(mensagem.curtidas) || 0;
  // Visual aprovado em 30/11/2026: minhas mensagens à esquerda (com avatar), as dos outros à direita (sem avatar) com o
  // curtir (= li) à esquerda do balão. Debaixo da minha: olho + quantos leram à esquerda e a hora à direita.
  const curtir = mensagem.apagada || minha
    ? null
    : html`<button type="button" class="c-chat-curtir" aria-pressed=${mensagem.curti ? 'true' : 'false'} title="Curtir = li a mensagem"
        aria-label="Curtir: li a mensagem" onClick=${() => aoCurtir(mensagem)}><${Ic} nome="thumbs-up" /><span>${total}</span></button>`;
  const leram = `${total} ${total === 1 ? 'pessoa leu' : 'pessoas leram'}`;
  // Imagem liberada: miniatura no balão e o balão do tamanho da imagem (amostra de 30/11/2026).
  const imagem = !mensagem.apagada && ehImagemLiberada(mensagem.anexo);
  const abrirConversa = aoAbrirConversa
    ? (evento) => {
        if (evento.target?.closest?.(ALVO_INTERNO)) return;
        if (window.getSelection?.()?.toString()) return; // estava selecionando texto para copiar
        aoAbrirConversa(mensagem);
      }
    : null;
  const teMarcou = Boolean(euId) && !minha && !mensagem.apagada && (mensagem.mencoes || []).some((m) => m.id === euId);
  return html`<article class=${`c-chat-msg${minha ? ' c-chat-msg--minha' : ''}${pendente ? ' c-chat-msg--pendente' : ''}${destaque || teMarcou ? ' c-chat-msg--destaque' : ''}`} data-id=${mensagem.id} tabIndex="-1">
    ${minha ? html`<${AvatarChat} avatar=${mensagem.autor_avatar} iniciais=${mensagem.autor_iniciais} />` : null}
    <div class=${`c-chat-coluna${imagem ? ' c-chat-coluna--imagem' : ''}`}>
      <div class=${`c-chat-balao${abrirConversa ? ' c-chat-balao--abre' : ''}`} onClick=${abrirConversa}
        title=${abrirConversa ? 'Abrir a conversa inteira' : null}>
        <div class="c-chat-meta">
          <span class="c-chat-quem">${minha ? 'Você' : mensagem.autor_nome}</span>
          ${(podeResponder || aoQuemLeu) && !mensagem.apagada
            ? html`<span class="c-chat-meta-acoes">
                ${aoQuemLeu
                  ? html`<button type="button" class="c-botao c-botao--texto c-botao--compacto" onClick=${() => aoQuemLeu(mensagem)}
                      aria-label="Quem leu este comunicado"><${Ic} nome="eye" />Quem leu</button>`
                  : null}
                ${podeResponder ? html`<button type="button" class="c-botao c-botao--texto c-botao--compacto" onClick=${() => aoResponder(mensagem)}
                  aria-label=${`Responder a ${mensagem.autor_nome}`}>Responder</button>` : null}
                ${podeEditar
                  ? html`<button type="button" class="c-botao c-botao--texto c-botao--compacto" onClick=${() => aoEditar(mensagem)}
                      aria-label="Editar sua mensagem">Editar</button>`
                  : null}
              </span>`
            : null}
        </div>
        ${mensagem.responde_a
          ? html`<div class="c-chat-cita" role="button" tabIndex="0" title="Ir para a mensagem original"
              onClick=${() => aoIrPara(mensagem.responde_a.id)}
              onKeyDown=${(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); aoIrPara(mensagem.responde_a.id); } }}>
              <b>${mensagem.responde_a.autor}:</b> ${mensagem.responde_a.apagada ? 'mensagem apagada' : mensagem.responde_a.trecho}</div>`
          : null}
        ${teMarcou ? html`<span class="c-selo c-selo--informacao c-chat-te-marcou"><${Ic} nome="at" />Te marcou</span>` : null}
        ${mensagem.apagada || mensagem.texto || !mensagem.anexo
          ? html`<p class="c-chat-texto">${mensagem.apagada ? html`<span class="c-chat-editado">Mensagem apagada</span>` : termo ? marcarTermo(mensagem.texto, termo) : comMarcacoes(mensagem.texto, mensagem.mencoes, euId)}${mensagem.editada && !mensagem.apagada
              ? html` <span class="c-chat-editado">(Editado)</span>`
              : null}</p>`
          : null}
        ${imagem
          ? html`<${MiniaturaImagem} anexo=${mensagem.anexo} autor=${minha ? 'Você' : mensagem.autor_nome} criadoEm=${mensagem.criado_em} aoAbrir=${aoAbrirAnexo} />`
          : mensagem.anexo ? html`<${AnexoNaMensagem} anexo=${mensagem.anexo} aoAbrir=${aoAbrirAnexo} />` : null}
      </div>
      <div class="c-chat-pe">
        ${minha && !mensagem.apagada
          ? html`<span class="c-chat-lidas" role="img" aria-label=${leram} title=${leram}><${Ic} nome="eye" />${total}</span>`
          : html`<span></span>`}
        <time class="c-chat-hora" dateTime=${mensagem.criado_em} title=${new Date(mensagem.criado_em).toLocaleString('pt-BR')}>${horaLocal(mensagem.criado_em)}</time>
      </div>
    </div>
    ${curtir}
    ${minha ? null : html`<${AvatarChat} avatar=${mensagem.autor_avatar} iniciais=${mensagem.autor_iniciais} />`}
  </article>`;
}

// A regra da conversa direta e o prazo de guarda ficam em Tecnologia > Chat (features/chat/admin.js). Aqui a lista de
// conversas, com fundo em bloco por grupo; "Novo canal" e "Editar canal" abrem a janela de configurar.js (07/12/2026).
function Lado({ canais, diretas = [], dmDisponivel = false, atual, aoEscolher, aoNovaConversa, aoNovoCanal = null, busca = '', aoBuscar }) {
  const unidades = [...new Set(canais.map((c) => c.unidade))];
  const varias = unidades.length > 1;
  const grupos = unidades
    .map((unidade) => ({ unidade, nome: canais.find((c) => c.unidade === unidade)?.unidade_nome || unidade, itens: canais.filter((c) => c.unidade === unidade) }))
    .filter((g) => g.itens.length);
  return html`<aside class="c-chat-lado" aria-label="Canais">
    <div class="c-chat-lado-cab">
      <label class="c-busca c-com-icone">
        <${Ic} nome="magnifying-glass" />
        <input type="search" class="c-entrada c-entrada--compacta" placeholder="Buscar mensagens" aria-label="Buscar mensagens em todas as conversas"
          value=${busca} onInput=${(e) => aoBuscar(e.target.value)}
          onKeyDown=${(e) => { if (e.key === 'Escape') { e.preventDefault(); aoBuscar(''); } }} />
      </label>
      ${aoNovoCanal
        ? html`<button type="button" class="c-botao c-botao--texto c-botao--compacto c-chat-lado-atalho" onClick=${aoNovoCanal}
            ><${Ic} nome="plus" />Novo canal</button>`
        : null}
    </div>
    <div class="c-chat-lado-corpo">
      ${grupos.length
        ? grupos.flatMap((g) => [
            html`<p key=${`g-${g.unidade}`} class="c-chat-grupo">${varias ? g.nome : 'Canais'}</p>`,
            html`<div key=${`c-${g.unidade}`} class="c-chat-grupo-caixa">
              ${g.itens.map((c) => html`<button key=${c.id} type="button" class="c-chat-item" aria-current=${c.id === atual ? 'true' : null}
                onClick=${() => aoEscolher(c.id)} title=${varias ? `${c.nome} · ${g.nome}` : c.nome}>
                <${Ic} nome=${c.tipo === 'comunicados' ? 'megaphone' : 'chat-text'} />
                <span class="c-chat-item-nome">${c.nome}${varias ? html`<span class="c-chat-item-unidade"> · ${g.nome}</span>` : null}</span>
                ${c.mencoes_nao_lidas
    ? html`<span class="c-chat-nao-lidas c-chat-nao-lidas--mencao" aria-label=${`${c.mencoes_nao_lidas} marcações para você`} title="Alguém te marcou neste canal"><${Ic} nome="at" />${c.mencoes_nao_lidas > 99 ? '99+' : c.mencoes_nao_lidas}</span>`
    : c.nao_lidas ? html`<span class="c-chat-nao-lidas" aria-label=${`${c.nao_lidas} não lidas`}>${c.nao_lidas > 99 ? '99+' : c.nao_lidas}</span>` : null}
              </button>`)}
            </div>`,
          ])
        : html`<p class="c-chat-grupo">Nenhum canal encontrado.</p>`}
      ${dmDisponivel
        ? [
            html`<p key="g-dm" class="c-chat-grupo">Mensagens diretas</p>`,
            diretas.length
              ? html`<div key="c-dm" class="c-chat-grupo-caixa">
                  ${diretas.map((d) => html`<button key=${`dm-${d.id}`} type="button" class="c-chat-item" aria-current=${d.id === atual ? 'true' : null}
                      onClick=${() => aoEscolher(d.id)} title=${`${d.nome} · ${d.unidade_nome}`}>
                      <${AvatarChat} avatar=${d.pessoa?.avatar} iniciais=${d.pessoa?.iniciais} />
                      <span class="c-chat-item-nome">${d.nome}</span>
                      ${d.nao_lidas ? html`<span class="c-chat-nao-lidas" aria-label=${`${d.nao_lidas} não lidas`}>${d.nao_lidas > 99 ? '99+' : d.nao_lidas}</span>` : null}
                    </button>`)}
                </div>`
              : null,
            html`<button key="dm-nova" type="button" class="c-botao c-botao--texto c-botao--compacto c-chat-novo" onClick=${aoNovaConversa}>
              <${Ic} nome="plus" />Nova conversa</button>`,
          ]
        : null}
    </div>
  </aside>`;
}

export function Escrever({ canal, respondendo, aoCancelarResposta, aoEnviar, editando = null, aoCancelarEdicao }) {
  const [texto, setTexto] = useState('');
  const [arquivo, setArquivo] = useState(null);
  const [print, setPrint] = useState(false); // o anexo atual veio do Ctrl+V
  const previa = useMemo(() => (arquivo && print && String(arquivo.type).startsWith('image/') ? URL.createObjectURL(arquivo) : ''), [arquivo, print]);
  useEffect(() => () => { if (previa) URL.revokeObjectURL(previa); }, [previa]);
  const seletor = useRef(null);
  const [marcados, setMarcados] = useState(() => new Map()); // id -> nome das pessoas marcadas neste texto
  const [arroba, setArroba] = useState(null); // { ini, termo } enquanto digita depois de um "@"
  const [opcaoArroba, setOpcaoArroba] = useState(0);
  const podeAnexar = canal.permite_anexos !== false && !editando;
  const [enviando, setEnviando] = useState(false);
  const [erro, setErro] = useState('');
  const campo = useRef(null);

  useEffect(() => {
    setTexto('');
    setErro('');
    setArquivo(null);
    setPrint(false);
    setMarcados(new Map());
    setArroba(null);
  }, [canal.id]);

  // @menção (Etapa 5c): a lista traz quem vê o canal; escolher troca "@an" por "@ANA LIMA " e guarda o id para o servidor.
  const marcaveis = useMarcaveis(canal.id, canal.tipo !== 'direta' && !editando);
  const opcoesArroba = arroba ? filtrarMarcaveis(marcaveis, arroba.termo) : [];
  const olharCursor = (alvo) => { setArroba(arrobaNoCursor(alvo.value, alvo.selectionStart)); setOpcaoArroba(0); };
  const marcar = (pessoa) => {
    const alvo = campo.current;
    const fim = alvo?.selectionStart ?? texto.length;
    const novo = `${texto.slice(0, arroba.ini)}@${pessoa.nome} ${texto.slice(fim)}`;
    if (novo.length > LIMITE) return;
    const cursor = arroba.ini + pessoa.nome.length + 2;
    setTexto(novo);
    setMarcados((m) => new Map(m).set(pessoa.id, pessoa.nome));
    setArroba(null);
    requestAnimationFrame(() => { alvo?.focus(); alvo?.setSelectionRange(cursor, cursor); });
  };
  // Anexo: confere tipo e tamanho aqui (mensagem clara antes de enviar); o servidor confere de novo pelo conteúdo.
  const escolher = (lista, colado = false) => {
    const escolhido = lista?.[0];
    if (!escolhido || !podeAnexar) return;
    const problema = erroDoArquivo(escolhido);
    setPrint(!problema && colado);
    setErro(problema);
    setArquivo(problema ? null : escolhido);
    campo.current?.focus();
  };
  // Ctrl+V com imagem na área de transferência (print de tela): vira anexo com nome automático. Texto colado segue normal.
  const aoColar = (evento) => {
    if (!podeAnexar) return;
    const item = [...(evento.clipboardData?.items || [])].find((i) => i.kind === 'file' && String(i.type).startsWith('image/'));
    const imagem = item?.getAsFile();
    if (!imagem) return;
    evento.preventDefault();
    const d = new Date();
    const p2 = (n) => String(n).padStart(2, '0');
    const ext = { 'image/jpeg': 'jpg', 'image/webp': 'webp' }[imagem.type] || 'png';
    const nome = `print-${d.getFullYear()}-${p2(d.getMonth() + 1)}-${p2(d.getDate())}-${p2(d.getHours())}${p2(d.getMinutes())}.${ext}`;
    escolher([new File([imagem], nome, { type: imagem.type })], true);
  };
  // Emoji escolhido na janelinha: entra na posição do cursor (ou no fim) e o foco volta ao campo.
  const inserirEmoji = (emoji) => {
    const alvo = campo.current;
    const ini = alvo?.selectionStart ?? texto.length;
    const fim = alvo?.selectionEnd ?? texto.length;
    const novo = `${texto.slice(0, ini)}${emoji}${texto.slice(fim)}`;
    if (novo.length > LIMITE) return;
    setTexto(novo);
    requestAnimationFrame(() => { alvo?.focus(); alvo?.setSelectionRange(ini + emoji.length, ini + emoji.length); });
  };
  const aoSoltar = (evento) => {
    if (!evento.dataTransfer?.files?.length) return;
    evento.preventDefault();
    escolher(evento.dataTransfer.files);
  };
  useEffect(() => {
    if (respondendo) campo.current?.focus();
  }, [respondendo?.id]);
  // Editar: o texto da mensagem vem para o campo; Enter salva, o x desiste.
  useEffect(() => {
    setErro('');
    if (editando) {
      setTexto(editando.texto);
      campo.current?.focus();
    } else {
      setTexto('');
    }
  }, [editando?.id]);

  const enviar = async (evento) => {
    evento?.preventDefault();
    const limpo = texto.trim();
    if ((!limpo && !arquivo) || enviando) return;
    if (limpo.length > LIMITE) {
      setErro(`A mensagem passou de ${LIMITE} caracteres.`);
      return;
    }
    setEnviando(true);
    setErro('');
    try {
      await aoEnviar(limpo, arquivo, idsMarcados(limpo, marcados));
      setMarcados(new Map());
      setTexto('');
      setArquivo(null);
      campo.current?.focus();
    } catch (e) {
      setErro(e?.message || 'Não foi possível enviar. Tente de novo.');
    } finally {
      setEnviando(false);
    }
  };
  const aoTeclar = (evento) => {
    if (arroba && opcoesArroba.length && !evento.isComposing) {
      if (evento.key === 'ArrowDown') { evento.preventDefault(); setOpcaoArroba((i) => (i + 1) % opcoesArroba.length); return; }
      if (evento.key === 'ArrowUp') { evento.preventDefault(); setOpcaoArroba((i) => (i - 1 + opcoesArroba.length) % opcoesArroba.length); return; }
      if (evento.key === 'Enter' || evento.key === 'Tab') { evento.preventDefault(); marcar(opcoesArroba[opcaoArroba] || opcoesArroba[0]); return; }
      if (evento.key === 'Escape') { evento.preventDefault(); setArroba(null); return; }
    }
    if (evento.key === 'Escape' && editando) { evento.preventDefault(); aoCancelarEdicao?.(); return; }
    if (evento.key === 'Enter' && !evento.shiftKey && !evento.isComposing) enviar(evento);
  };
  const tamanho = texto.trim().length;

  return html`<form class="c-chat-escrever" onSubmit=${enviar} onDragOver=${(e) => { if (podeAnexar && e.dataTransfer?.types?.includes('Files')) e.preventDefault(); }}
    onDrop=${aoSoltar}>
    ${editando
      ? html`<div class="c-chat-respondendo">Editando <b>sua mensagem</b>
          <button type="button" class="c-botao c-botao--texto c-botao--icone c-botao--compacto" aria-label="Cancelar edição" title="Cancelar edição"
            onClick=${aoCancelarEdicao}><${Ic} nome="x" /></button>
        </div>`
      : null}
    ${respondendo && !editando
      ? html`<div class="c-chat-respondendo">Respondendo a <b>${respondendo.autor_nome}</b>
          <button type="button" class="c-botao c-botao--texto c-botao--icone c-botao--compacto" aria-label="Cancelar resposta" title="Cancelar resposta"
            onClick=${aoCancelarResposta}><${Ic} nome="x" /></button>
        </div>`
      : null}
    ${arquivo
      ? html`<div class="c-chat-respondendo ${previa ? 'c-chat-print' : ''}">${previa
            ? html`<img class="c-chat-print-previa" src=${previa} alt="Prévia do print colado" />`
            : html`<${Ic} nome="paperclip" />`}
          <span class="c-chat-print-info"><b>${arquivo.name}</b> · ${tamanhoLegivel(arquivo.size)}${previa ? html`<br /><span class="c-ajuda">Print colado. Confira antes de enviar.</span>` : null}</span>
          <button type="button" class="c-botao c-botao--texto c-botao--icone c-botao--compacto" aria-label="Tirar o anexo" title="Tirar o anexo"
            onClick=${() => { setArquivo(null); setPrint(false); }}><${Ic} nome="x" /></button>
        </div>`
      : null}
    ${erro ? html`<${Faixa} tom="perigo" icone="warning">${erro}</${Faixa}>` : null}
    ${arroba && opcoesArroba.length ? html`<${MenuMencao} itens=${opcoesArroba} ativo=${opcaoArroba} aoEscolher=${marcar} />` : null}
    <textarea ref=${campo} rows="2" placeholder=${`Escreva para ${canal.nome}`} aria-label=${`Mensagem para ${canal.nome}`}
      value=${texto} maxLength=${LIMITE} onInput=${(e) => { setTexto(e.target.value); olharCursor(e.target); }} onKeyDown=${aoTeclar} onKeyUp=${(e) => { if (e.key.startsWith('Arrow') && !opcoesArroba.length) olharCursor(e.target); }} onClick=${(e) => olharCursor(e.target)} onBlur=${() => setArroba(null)} onPaste=${aoColar}></textarea>
    <div class="c-chat-escrever-barra">
      ${podeAnexar
        ? html`<button type="button" class="c-botao c-botao--secundario c-botao--compacto" onClick=${() => seletor.current?.click()}>
              <${Ic} nome="paperclip" />Anexar</button>
            <input type="file" hidden accept=${ACEITA} ref=${seletor} aria-label="Escolher arquivo para anexar"
              onChange=${(e) => { escolher(e.target.files); e.target.value = ''; }} />`
        : null}
      <${SeletorEmoji} aoEscolher=${inserirEmoji} />
      <span class="c-ajuda">${tamanho >= AVISO_LIMITE ? `${tamanho} de ${LIMITE} caracteres` : editando ? 'Enter salva · Esc desiste' : `Enter envia · Shift+Enter quebra a linha · @ marca alguém${podeAnexar ? ' · Ctrl+V cola um print' : ''}`}</span>
      <button type="submit" class="c-botao c-botao--principal c-botao--compacto" disabled=${(!tamanho && !arquivo) || enviando || null}>
        ${editando
          ? html`<${Ic} nome="check" />${enviando ? 'Salvando…' : 'Salvar'}`
          : html`<${Ic} nome="paper-plane-tilt" />${enviando ? 'Enviando…' : 'Enviar'}`}
      </button>
    </div>
  </form>`;
}

// Busca dentro da conversa (amostra de 27/11/2026): campo + "2 de 3" + anterior/próximo + fechar. Usa a busca do servidor
// restrita a esta conversa (GET /chat/busca?canal=), que já respeita quem vê o quê; a mensagem achada que ainda não está
// carregada abre com as mensagens em volta (o mesmo caminho de "Ir para a mensagem").
function BuscaNaConversa({ texto, aoTexto, achados, indice, temMais, buscando, termo, aoAnterior, aoProximo, aoFechar, linha = false, campoRef }) {
  const total = achados.length;
  const contagem = !termo
    ? ''
    : buscando && !total
      ? 'Buscando…'
      : total
        ? `${indice + 1} de ${total}${temMais ? '+' : ''}`
        : 'Nenhum resultado';
  return html`<span class=${`c-chat-busca-conversa${linha ? ' c-chat-busca-conversa--linha' : ''}`} role="search">
    <label class="c-busca c-com-icone">
      <${Ic} nome="magnifying-glass" />
      <input ref=${campoRef} type="search" class="c-entrada c-entrada--compacta" placeholder="Buscar nesta conversa" aria-label="Buscar nesta conversa"
        value=${texto} onInput=${(e) => aoTexto(e.target.value)}
        onKeyDown=${(e) => {
          if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); aoFechar(); }
          else if (e.key === 'Enter') { e.preventDefault(); if (e.shiftKey) aoProximo(); else aoAnterior(); }
        }} />
    </label>
    <span class="c-ajuda" aria-live="polite">${contagem}</span>
    <button type="button" class="c-botao c-botao--texto c-botao--icone c-botao--compacto" title="Achado anterior" aria-label="Achado anterior"
      disabled=${!total || (indice >= total - 1 && !temMais) || null} onClick=${aoAnterior}><${Ic} nome="caret-up" /></button>
    <button type="button" class="c-botao c-botao--texto c-botao--icone c-botao--compacto" title="Próximo achado" aria-label="Próximo achado"
      disabled=${!total || indice <= 0 || null} onClick=${aoProximo}><${Ic} nome="caret-down" /></button>
    <button type="button" class="c-botao c-botao--texto c-botao--icone c-botao--compacto" title="Fechar a busca" aria-label="Fechar a busca"
      onClick=${aoFechar}><${Ic} nome="x" /></button>
  </span>`;
}

// Conversa inteira num modal grande (30/11/2026): clique num balão. Reaproveita a própria Conversa (envio, curtir, tempo
// real); o título é o nome do canal e o X é o da Janela do DS. Abre em volta da mensagem clicada.
// Vai para o <body> (portal): dentro da janela flutuante herdaria o modo compacto dela (sem Responder, sem a dica).
function ConversaModal({ canal, eu, admin, foco, aoFechar }) {
  return createPortal(html`<${Janela} titulo=${canal.nome} rotulo=${`Conversa ${canal.nome}`} tamanho="grande" onClose=${aoFechar}>
    <${Conversa} canal=${canal} eu=${eu} admin=${admin} foco=${foco} variante="modal" />
  </${Janela}>`, document.body);
}

// `variante`: 'tela' (tela cheia), 'janela' (janela flutuante, cabeçalho enxuto com `acoes` à direita) ou 'modal'
// (dentro do modal da conversa inteira: sem cabeçalho próprio, só a ajuda e a lupa ao lado do título da Janela).
export function Conversa({ canal, eu, admin = false, foco = null, variante = 'tela', acoes = null }) {
  const [mensagens, setMensagens] = useState([]);
  const [carregando, setCarregando] = useState(true);
  const [temMais, setTemMais] = useState(false);
  const [carregandoAntigas, setCarregandoAntigas] = useState(false);
  const [erro, setErro] = useState('');
  const [respondendo, setRespondendo] = useState(null);
  const [editando, setEditando] = useState(null);
  const [quemLeu, setQuemLeu] = useState(null);
  const [configurando, setConfigurando] = useState(false); // "Editar canal" de quem criou (o servidor confere de novo)
  const [destacada, setDestacada] = useState(null);
  const [temDepois, setTemDepois] = useState(false);
  const [agora, setAgora] = useState(() => Date.now());
  const lista = useRef(null);
  const colarNoFim = useRef(true);
  const ultimaMarcada = useRef(0);
  const janela = variante === 'janela';
  const modal = variante === 'modal';
  // Busca dentro da conversa: na tela cheia o campo fica sempre no cabeçalho; na janela e no modal abre pela lupa.
  const [buscaAberta, setBuscaAberta] = useState(false); // começa recolhida (só a lupa), como na amostra de 30/11
  const [textoBusca, setTextoBusca] = useState('');
  const [termoBusca, setTermoBusca] = useState('');
  const [achados, setAchados] = useState([]); // ids, do mais recente para o mais antigo
  const [proximoBusca, setProximoBusca] = useState(null);
  const [indiceAchado, setIndiceAchado] = useState(0);
  const [buscando, setBuscando] = useState(false);
  const pedidoBusca = useRef(0);
  const rolarPara = useRef(null);
  const campoBusca = useRef(null);
  const [conversaModal, setConversaModal] = useState(null); // id da mensagem clicada (o modal abre em volta dela)
  // Com o modal da MESMA conversa aberto por cima, esta fica quieta: quem marca "lido" e recarrega é o modal
  // (sem POST /lido nem recarga em dobro). Ao fechar, recarrega uma vez se algo foi adiado.
  const pausada = useRef(false);
  pausada.current = Boolean(conversaModal);
  const recarregarDepois = useRef(false);

  const marcarLido = (ids) => {
    const maior = Math.max(0, ...ids);
    if (!maior || maior <= ultimaMarcada.current || document.visibilityState !== 'visible') return;
    ultimaMarcada.current = maior;
    if (pausada.current) return; // o modal já marcou
    zerarNaoLidas(canal.id);
    marcarLidoChat(canal.id, maior).catch(() => {});
  };

  const carregar = async () => {
    try {
      const resposta = await listarMensagensChat(canal.id);
      setMensagens((atuais) => juntar(atuais, resposta.mensagens || []));
      setTemMais((atual) => atual || Boolean(resposta.tem_mais));
      setErro('');
      marcarLido((resposta.mensagens || []).map((m) => m.id));
    } catch (e) {
      setErro(e?.message || 'Não foi possível carregar as mensagens.');
    } finally {
      setCarregando(false);
    }
  };

  useEffect(() => {
    setMensagens([]);
    setTemMais(false);
    setCarregando(true);
    setRespondendo(null);
    setEditando(null);
    colarNoFim.current = true;
    ultimaMarcada.current = 0;
    // O modal fica por cima da mesma conversa já aberta: quem marca a conversa à vista (avisos) é a de baixo.
    if (!modal) definirCanalAberto(canal.id);
    if (foco) {
      // Veio da busca: abre com 25 antes e 25 depois da mensagem, rola até ela e destaca por um instante.
      colarNoFim.current = false;
      listarMensagensEmVoltaChat(canal.id, foco)
        .then((resposta) => {
          setMensagens(resposta.mensagens || []);
          setTemMais(Boolean(resposta.tem_mais));
          setTemDepois(Boolean(resposta.tem_depois));
          setDestacada(foco);
          requestAnimationFrame(() => {
            const alvo = lista.current?.querySelector(`[data-id="${foco}"]`);
            alvo?.scrollIntoView({ block: 'center' });
            alvo?.focus({ preventScroll: true });
          });
          setTimeout(() => setDestacada(null), 2000);
        })
        .catch((e) => setErro(e?.message || 'Não foi possível abrir a mensagem.'))
        .finally(() => setCarregando(false));
    } else {
      carregar();
    }
    const desligar = aoEventoChat((evento) => {
      if (evento.tipo === 'mensagem' && evento.id_canal === canal.id) {
        setMensagens((atuais) => juntar(atuais, [evento.mensagem]));
        marcarLido([evento.mensagem.id]);
      } else if (evento.tipo === 'curtida' && evento.id_canal === canal.id) {
        setMensagens((atuais) => atuais.map((m) => (m.id === evento.id_mensagem ? { ...m, curtidas: evento.curtidas } : m)));
      } else if ((evento.tipo === 'editada' || evento.tipo === 'atualizada') && evento.id_canal === canal.id) {
        setMensagens((atuais) => (atuais.some((m) => m.id === evento.mensagem.id) ? juntar(atuais, [evento.mensagem]) : atuais));
      } else if (evento.tipo === 'consulta' || evento.tipo === 'reconectou') {
        if (pausada.current) { recarregarDepois.current = true; return; }
        carregar(); // sem tempo real (ou voltando dele): busca as últimas e junta sem duplicar
      }
    });
    const aoVoltar = () => {
      if (document.visibilityState === 'visible') setMensagens((atuais) => (marcarLido(atuais.map((m) => m.id)), atuais));
    };
    document.addEventListener('visibilitychange', aoVoltar);
    return () => {
      desligar();
      document.removeEventListener('visibilitychange', aoVoltar);
      if (!modal) definirCanalAberto(null);
    };
  }, [canal.id, foco]);

  // Busca na conversa: 2+ letras, 300 ms depois de parar de digitar.
  useEffect(() => {
    const limpo = textoBusca.trim();
    if (limpo.length < 2) {
      setTermoBusca('');
      return undefined;
    }
    const t = setTimeout(() => setTermoBusca(limpo), 300);
    return () => clearTimeout(t);
  }, [textoBusca]);

  // Leva a lista até a mensagem achada; se ela não está carregada, abre a conversa em volta dela.
  const mostrarAchado = async (id) => {
    if (!id) return;
    colarNoFim.current = false;
    setDestacada(id);
    rolarPara.current = id;
    if (lista.current?.querySelector(`[data-id="${id}"]`)) {
      setMensagens((atuais) => [...atuais]); // re-renderiza para o efeito de rolagem rodar
      return;
    }
    try {
      const resposta = await listarMensagensEmVoltaChat(canal.id, id);
      setMensagens(resposta.mensagens || []);
      setTemMais(Boolean(resposta.tem_mais));
      setTemDepois(Boolean(resposta.tem_depois));
    } catch (e) {
      setErro(e?.message || 'Não foi possível abrir a mensagem.');
    }
  };

  const daConversa = (r) => (r.resultados || []).filter((x) => (x.canal?.id ?? canal.id) === canal.id).map((x) => x.id);

  useEffect(() => {
    const meu = ++pedidoBusca.current;
    setAchados([]);
    setProximoBusca(null);
    setIndiceAchado(0);
    if (!termoBusca) {
      setBuscando(false);
      setDestacada(null);
      return;
    }
    setBuscando(true);
    buscarMensagensChat(termoBusca, null, canal.id)
      .then((r) => {
        if (meu !== pedidoBusca.current) return; // resposta de um termo antigo
        const ids = daConversa(r);
        setAchados(ids);
        setProximoBusca(r.proximo || null);
        if (ids.length) mostrarAchado(ids[0]);
        else setDestacada(null);
      })
      .catch((e) => { if (meu === pedidoBusca.current) setErro(e?.message || 'Não foi possível buscar nesta conversa.'); })
      .finally(() => { if (meu === pedidoBusca.current) setBuscando(false); });
  }, [termoBusca, canal.id]);

  useEffect(() => {
    const id = rolarPara.current;
    if (!id) return;
    const alvo = lista.current?.querySelector(`[data-id="${id}"]`);
    if (!alvo) return;
    rolarPara.current = null;
    alvo.scrollIntoView({ block: 'center' });
  }, [mensagens]);

  const achadoAnterior = async () => {
    // "Anterior" = mais antigo. No fim da página de resultados, pede a próxima ao servidor.
    if (indiceAchado < achados.length - 1) {
      setIndiceAchado(indiceAchado + 1);
      mostrarAchado(achados[indiceAchado + 1]);
      return;
    }
    if (!proximoBusca || buscando) return;
    const meu = pedidoBusca.current;
    setBuscando(true);
    try {
      const r = await buscarMensagensChat(termoBusca, proximoBusca, canal.id);
      if (meu !== pedidoBusca.current) return;
      const mais = daConversa(r);
      setProximoBusca(r.proximo || null);
      if (mais.length) {
        setAchados((atuais) => [...atuais, ...mais]);
        setIndiceAchado(achados.length);
        mostrarAchado(mais[0]);
      }
    } catch (e) {
      setErro(e?.message || 'Não foi possível buscar nesta conversa.');
    } finally {
      setBuscando(false);
    }
  };
  const proximoAchado = () => {
    if (indiceAchado <= 0) return;
    setIndiceAchado(indiceAchado - 1);
    mostrarAchado(achados[indiceAchado - 1]);
  };
  const fecharBusca = () => {
    setTextoBusca('');
    setTermoBusca('');
    setDestacada(null);
    setBuscaAberta(false);
  };
  const fecharModal = () => {
    setConversaModal(null);
    pausada.current = false;
    if (recarregarDepois.current) { recarregarDepois.current = false; carregar(); }
  };
  const abrirBusca = () => {
    setBuscaAberta(true);
    requestAnimationFrame(() => campoBusca.current?.focus());
  };

  // O botão Editar some quando o prazo de 15 minutos passa (o servidor recusa depois disso de qualquer jeito).
  useEffect(() => {
    const t = setInterval(() => setAgora(Date.now()), 30000);
    return () => clearInterval(t);
  }, []);

  // Clicar na citação leva até a mensagem original, se ela já está carregada na tela.
  const irPara = (id) => {
    const alvo = lista.current?.querySelector(`[data-id="${id}"]`);
    if (!alvo) return;
    colarNoFim.current = false;
    alvo.scrollIntoView({ block: 'center', behavior: 'smooth' });
    alvo.focus({ preventScroll: true });
  };

  // Mensagem nova: desce até o fim só se a pessoa já estava lá embaixo (não arranca quem está lendo as antigas).
  useEffect(() => {
    const caixa = lista.current;
    if (caixa && colarNoFim.current) caixa.scrollTop = caixa.scrollHeight;
  }, [mensagens.length, carregando]);

  // O campo de escrever cresceu (anexo escolhido, resposta, erro): a lista encolhe; quem estava no fim continua no fim.
  useEffect(() => {
    const caixa = lista.current;
    if (!caixa || typeof ResizeObserver === 'undefined') return undefined;
    const observador = new ResizeObserver(() => { if (colarNoFim.current) caixa.scrollTop = caixa.scrollHeight; });
    observador.observe(caixa);
    return () => observador.disconnect();
  }, [carregando]);

  const aoRolar = () => {
    const caixa = lista.current;
    if (caixa) colarNoFim.current = caixa.scrollHeight - caixa.scrollTop - caixa.clientHeight < PERTO_DO_FIM_PX;
    // Aberta pela busca no meio da conversa: chegando ao fim, traz as mais recentes (juntando sem duplicar).
    if (temDepois && colarNoFim.current) {
      setTemDepois(false);
      carregar();
    }
  };

  const carregarAntigas = async () => {
    const caixa = lista.current;
    const alturaAntes = caixa?.scrollHeight || 0;
    setCarregandoAntigas(true);
    try {
      const resposta = await listarMensagensChat(canal.id, mensagens[0]?.id);
      colarNoFim.current = false;
      setMensagens((atuais) => juntar(atuais, resposta.mensagens || []));
      setTemMais(Boolean(resposta.tem_mais));
      requestAnimationFrame(() => {
        if (caixa) caixa.scrollTop += caixa.scrollHeight - alturaAntes;
      });
    } catch (e) {
      setErro(e?.message || 'Não foi possível carregar as mensagens anteriores.');
    } finally {
      setCarregandoAntigas(false);
    }
  };

  const comunicados = canal.tipo === 'comunicados';
  const alternarCurtida = async (mensagem) => {
    try {
      const r = mensagem.curti ? await descurtirMensagemChat(mensagem.id) : await curtirMensagemChat(mensagem.id);
      setMensagens((atuais) => atuais.map((m) => (m.id === r.id_mensagem ? { ...m, curtidas: r.curtidas, curti: r.curti } : m)));
      if (comunicados) recarregarCanais(); // contador de pendentes e a faixa
    } catch (e) {
      setErro(e?.message || 'Não foi possível registrar a leitura.');
    }
  };

  const abrir = (anexo) => abrirAnexo(anexo).catch((e) => setErro(e?.message || 'Não foi possível abrir o arquivo.'));

  const enviar = async (texto, arquivo = null, mencoes = []) => {
    if (arquivo) {
      const nova = await enviarAnexoChat(canal.id, arquivo, texto, respondendo?.id || null, mencoes);
      colarNoFim.current = true;
      setMensagens((atuais) => juntar(atuais, [nova]));
      ultimaMarcada.current = Math.max(ultimaMarcada.current, nova.id);
      setRespondendo(null);
      return;
    }
    if (editando) {
      const editada = await editarMensagemChat(editando.id, texto);
      setMensagens((atuais) => juntar(atuais, [editada]));
      setEditando(null);
      return;
    }
    const nova = await enviarMensagemChat(canal.id, texto, respondendo?.id || null, mencoes);
    colarNoFim.current = true;
    setMensagens((atuais) => juntar(atuais, [nova]));
    ultimaMarcada.current = Math.max(ultimaMarcada.current, nova.id);
    setRespondendo(null);
  };

  const direta = canal.tipo === 'direta';
  const nomesQueEnviam = (canal.quem_envia || []).map((p) => p.nome);
  const quem = canal.todos_enviam || !nomesQueEnviam.length ? 'Todos enviam' : `Só ${frase(nomesQueEnviam)} ${nomesQueEnviam.length === 1 ? 'envia' : 'enviam'}`;
  const pessoas = canal.pessoas === 1 ? '1 pessoa' : `${canal.pessoas} pessoas`;

  let diaAnterior = '';
  const busca = html`<${BuscaNaConversa} texto=${textoBusca} aoTexto=${setTextoBusca} achados=${achados} indice=${indiceAchado}
    temMais=${Boolean(proximoBusca)} buscando=${buscando} termo=${termoBusca} aoAnterior=${achadoAnterior} aoProximo=${proximoAchado}
    aoFechar=${fecharBusca} linha=${janela || modal} campoRef=${campoBusca} />`;
  const lupa = html`<button type="button" class="c-botao c-botao--texto c-botao--icone c-botao--compacto" title="Buscar nesta conversa" aria-label="Buscar nesta conversa"
    aria-pressed=${buscaAberta ? 'true' : 'false'} onClick=${() => (buscaAberta ? fecharBusca() : abrirBusca())}><${Ic} nome="magnifying-glass" /></button>`;
  const classe = `c-chat-centro${janela ? ' c-chat-flutua-conversa' : ''}${modal ? ' c-chat-modal' : ''}`;
  return html`<section class=${classe} aria-label=${`Conversa ${canal.nome}`}>
    ${janela
      ? html`<div class="c-chat-cab c-chat-flutua-cab">
          <h1>${canal.nome}</h1>
          <span class="c-chat-flutua-acoes">
            ${lupa}
            ${acoes}
          </span>
        </div>
        ${buscaAberta ? busca : null}`
      : modal
        ? html`<div class="c-chat-modal-acoes">
            <span class="c-ajuda">${direta ? `Conversa direta · ${canal.unidade_nome}` : `${canal.unidade_nome} · ${pessoas}`}</span>
            ${lupa}
          </div>
          ${buscaAberta ? busca : null}`
        : html`<div class="c-chat-cab">
          <${Ic} nome=${direta ? 'user' : canal.tipo === 'comunicados' ? 'megaphone' : 'chat-text'} />
          <h1>${canal.nome}</h1>
          <span class="c-ajuda">${direta ? `Conversa direta${canal.pessoa?.cargo ? ` · ${canal.pessoa.cargo}` : ''} · ${canal.unidade_nome}` : `${canal.unidade_nome} · ${quem} · ${pessoas}`}</span>
          ${buscaAberta ? busca : html`<span class="c-chat-cab-lupa">${canal.pode_editar
            ? html`<button type="button" class="c-botao c-botao--texto c-botao--icone c-botao--compacto" onClick=${() => setConfigurando(true)}
                title="Editar canal" aria-label="Editar canal"><${Ic} nome="pencil-simple" /></button>`
            : null}${lupa}</span>`}
        </div>`}

    ${comunicados && canal.pendentes > 0
      ? html`<div class="c-faixa c-faixa--atencao c-chat-pendente" role="status"><${Ic} nome="warning" /><span class="c-faixa-txt">${canal.pendentes === 1
          ? '1 comunicado esperando sua leitura. Curta a mensagem para confirmar que leu.'
          : `${canal.pendentes} comunicados esperando sua leitura. Curta as mensagens para confirmar que leu.`}</span></div>`
      : null}
    <div class="c-chat-lista" ref=${lista} onScroll=${aoRolar} role="log" aria-live="polite" aria-relevant="additions">
      ${carregando
        ? html`<${Esqueleto} linhas=${6} />`
        : html`
            ${temMais
              ? html`<button type="button" class="c-botao c-botao--texto c-botao--compacto c-chat-antigas"
                  disabled=${carregandoAntigas || null} onClick=${carregarAntigas}>${carregandoAntigas ? 'Carregando…' : 'Carregar mensagens anteriores'}</button>`
              : null}
            ${erro ? html`<${Faixa} tom="perigo" icone="warning">${erro}</${Faixa}>` : null}
            ${!mensagens.length && !erro
              ? html`<${Estado} icone="chat-circle" titulo="Nenhuma mensagem ainda" texto=${canal.pode_enviar ? `Comece a conversa em ${canal.nome}.` : 'As mensagens deste canal aparecem aqui.'} />`
              : null}
            ${mensagens.flatMap((m) => {
              const dia = diaLocal(m.criado_em);
              const itens = dia !== diaAnterior ? [html`<span key=${`d-${dia}`} class="c-chat-dia">${rotuloDia(m.criado_em)}</span>`] : [];
              diaAnterior = dia;
              const minha = Boolean(eu && m.autor_login === eu.login);
              itens.push(html`<${Mensagem} key=${m.id} mensagem=${m} minha=${minha} podeResponder=${canal.pode_enviar}
                aoResponder=${(alvo) => { setEditando(null); setRespondendo(alvo); }} aoIrPara=${irPara} aoAbrirAnexo=${abrir}
                podeEditar=${minha && canal.pode_enviar && dentroDoPrazo(m, agora)} aoEditar=${(alvo) => { setRespondendo(null); setEditando(alvo); }}
                pendente=${comunicados && !minha && !m.curti && !m.apagada} aoCurtir=${alternarCurtida}
                aoQuemLeu=${comunicados && (minha || admin) ? setQuemLeu : null} destaque=${destacada === m.id}
                termo=${achados.length ? termoBusca : ''} euId=${eu?.id || null} aoAbrirConversa=${modal ? null : (alvo) => setConversaModal(alvo.id)} />`);
              return itens;
            })}
          `}
    </div>
    ${canal.pode_enviar
      ? html`<${Escrever} canal=${canal} respondendo=${respondendo} aoCancelarResposta=${() => setRespondendo(null)} aoEnviar=${enviar}
          editando=${editando} aoCancelarEdicao=${() => setEditando(null)} />`
      : html`<div class="c-faixa c-faixa--informacao c-chat-so-le" role="status"><${Ic} nome="info" /><div class="c-faixa-txt"><p>${canal.fechado ? 'Canal fechado. Ninguém envia mensagens aqui.' : 'Neste canal você só lê.'}</p></div></div>`}
    ${quemLeu ? html`<${QuemLeu} mensagem=${quemLeu} canal=${canal} aoFechar=${() => setQuemLeu(null)} />` : null}
    ${configurando
      ? html`<${ConfigurarCanal} canal=${canal} aoFechar=${() => setConfigurando(false)}
          aoSalvar=${() => { setConfigurando(false); recarregarCanais(); }} />`
      : null}
    ${conversaModal
      ? html`<${ConversaModal} canal=${canal} eu=${eu} admin=${admin} foco=${conversaModal} aoFechar=${fecharModal} />`
      : null}
  </section>`;
}

export function TelaChat({ admin = false, podeCriar = false }) {
  const chat = useChatEstado();
  const [atual, setAtual] = useState(() => conversaDaJanela()); // "Abrir em tela cheia" da janela flutuante
  const [novaConversa, setNovaConversa] = useState(false);
  const [novoCanal, setNovoCanal] = useState(false);
  const [busca, setBusca] = useState(''); // o que está no campo
  const [termo, setTermo] = useState(''); // o que está sendo buscado (2+ letras, 300 ms depois de parar de digitar)
  const [foco, setFoco] = useState(null); // { canal, id } vindo de "Ir para a mensagem"
  const conversas = [...chat.canais, ...chat.diretas];

  useEffect(() => {
    const limpo = busca.trim();
    if (limpo.length < 2) {
      setTermo('');
      return undefined;
    }
    const t = setTimeout(() => setTermo(limpo), 300);
    return () => clearTimeout(t);
  }, [busca]);

  useEffect(() => {
    iniciarChat();
  }, []);
  // Clique na notificação do navegador: abre a conversa aqui na tela cheia.
  useEffect(() => aoEventoChat((evento) => {
    if (evento.tipo !== 'abrir') return;
    setFoco(null);
    setBusca('');
    setAtual(evento.id_canal);
  }), []);
  useEffect(() => {
    if (!chat.canais.length) return;
    if (!conversas.some((c) => c.id === atual)) setAtual(chat.canais[0].id);
  }, [conversas.map((c) => c.id).join(',')]);

  const canal = useMemo(() => conversas.find((c) => c.id === atual) || null, [chat.canais, chat.diretas, atual]);

  if (!chat.carregado) {
    return html`<div class="c-chat"><div class="c-chat-centro"><${Esqueleto} linhas=${8} /></div></div>`;
  }
  if (!chat.canais.length) {
    return html`<div class="c-chat">
      <div class="c-chat-centro">
        ${chat.erro
          ? html`<${Estado} icone="warning" titulo="Não foi possível abrir o Chat" texto=${chat.erro} />`
          : html`<${Estado} icone="chat-circle" titulo="Nenhum canal por aqui" texto="O Chat aparece quando está ligado numa Unidade a que você está vinculado. Quem administra liga a função Chat em Acessos." />`}
      </div>
    </div>`;
  }
  const aoAbrirConversa = async (dm) => {
    setNovaConversa(false);
    await recarregarCanais();
    setAtual(dm.id);
  };
  return html`<div class="c-chat">
    <${Lado} canais=${chat.canais} diretas=${chat.diretas} dmDisponivel=${chat.dmDisponivel} atual=${atual}
      aoEscolher=${(id) => { setFoco(null); setBusca(''); setAtual(id); }} busca=${busca} aoBuscar=${setBusca}
      aoNovaConversa=${() => setNovaConversa(true)} aoNovoCanal=${podeCriar ? () => setNovoCanal(true) : null} />
    ${termo
      ? html`<${ResultadosBusca} termo=${termo} aoFechar=${() => setBusca('')}
          aoIr=${(r) => { setFoco({ canal: r.canal.id, id: r.id }); setAtual(r.canal.id); setBusca(''); }} />`
      : canal
        ? html`<${Conversa} key=${`${canal.id}-${foco && foco.canal === canal.id ? foco.id : ''}`} canal=${canal} eu=${chat.eu} admin=${admin}
            foco=${foco && foco.canal === canal.id ? foco.id : null} />`
        : null}
    ${novaConversa ? html`<${NovaConversa} aoFechar=${() => setNovaConversa(false)} aoAbrir=${aoAbrirConversa} />` : null}
    ${novoCanal
      ? html`<${ConfigurarCanal} unidadeInicial=${canal?.unidade || chat.canais[0]?.unidade || ''} aoFechar=${() => setNovoCanal(false)}
          aoSalvar=${async (salvo) => { setNovoCanal(false); await recarregarCanais(); setFoco(null); setBusca(''); setAtual(salvo.id); }} />`
      : null}
  </div>`;
}

// Tela "Chat" dentro da moldura do Conecta (mesmo topo das outras telas).
export function TelaChatPagina({ controlador }) {
  const admin = Boolean(controlador?.possuiPermissao?.('chat.administrar'));
  const podeCriar = admin || Boolean(controlador?.possuiPermissao?.('chat.canais.criar'));
  return html`<${PainelRh} screenId="screen-chat" navAtiva="screen-chat" subtituloMarca="Chat" placeholderBusca="Buscar no Conecta" controlador=${controlador}>
    <${TelaChat} admin=${admin} podeCriar=${podeCriar} />
  </${PainelRh}>`;
}

import { html, useEffect, useMemo, useRef, useState } from '../../infraestrutura-react.js';
import { PainelRh } from '../../ui/componentes-compartilhados.js';
import { Estado, Esqueleto, Faixa, Ic } from '../../ui/components/ds.js?v=20261106-wfm';
import {
  curtirMensagemChat,
  descurtirMensagemChat,
  editarMensagemChat,
  enviarAnexoChat,
  enviarMensagemChat,
  listarMensagensChat,
  listarMensagensEmVoltaChat,
  marcarLidoChat,
  obterRetencaoChat,
} from '../../services/api/chat.js';
import { ResultadosBusca } from './busca.js?v=20261114-chat10';
import { NovaConversa, RegraConversaDireta } from './diretas.js?v=20261114-chat10';
import { QuemLeu } from './leitura.js?v=20261114-chat10';
import { ACEITA, AnexoNaMensagem, abrirAnexo, erroDoArquivo, tamanhoLegivel } from './anexos.js?v=20261114-chat10';
import { aoEventoChat, definirCanalAberto, iniciarChat, recarregarCanais, useChatEstado, zerarNaoLidas } from '../../shared/chat-tempo-real.js?v=20261114-chat10';
import { ConfigurarCanal } from './configurar.js?v=20261114-chat10';
import { PrazoGuarda } from './retencao.js?v=20261114-chat10';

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

function Mensagem({ mensagem, minha, aoResponder, podeResponder, podeEditar, aoEditar, aoIrPara, aoAbrirAnexo, pendente = false, aoCurtir, aoQuemLeu = null, destaque = false }) {
  const total = Number(mensagem.curtidas) || 0;
  // Curtir = li (amostra v5): na mensagem dos outros é botão; na minha, só o número de quem leu.
  const curtir = mensagem.apagada
    ? null
    : minha
      ? html`<span class="c-chat-curtir c-chat-curtir--minha" title=${`${total} ${total === 1 ? 'pessoa leu' : 'pessoas leram'}`}><${Ic} nome="thumbs-up" />${total}</span>`
      : html`<button type="button" class="c-chat-curtir" aria-pressed=${mensagem.curti ? 'true' : 'false'} title="Curtir = li a mensagem"
          aria-label="Curtir: li a mensagem" onClick=${() => aoCurtir(mensagem)}><${Ic} nome="thumbs-up" /><span>${total}</span></button>`;
  return html`<article class=${`c-chat-msg${minha ? ' c-chat-msg--minha' : ''}${pendente ? ' c-chat-msg--pendente' : ''}${destaque ? ' c-chat-msg--destaque' : ''}`} data-id=${mensagem.id} tabIndex="-1">
    <span class="c-avatar" aria-hidden="true">${mensagem.autor_iniciais}</span>
    <div>
      <div class="c-chat-meta">
        <span class="c-chat-quem">${minha ? 'Você' : mensagem.autor_nome}</span>
        ${mensagem.autor_cargo ? html`<span class="c-chat-cargo">${mensagem.autor_cargo}</span>` : null}
        <time class="c-chat-hora" dateTime=${mensagem.criado_em} title=${new Date(mensagem.criado_em).toLocaleString('pt-BR')}>${horaLocal(mensagem.criado_em)}</time>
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
      ${mensagem.apagada || mensagem.texto || !mensagem.anexo
        ? html`<p class="c-chat-texto">${mensagem.apagada ? html`<span class="c-chat-editado">Mensagem apagada</span>` : mensagem.texto}${mensagem.editada && !mensagem.apagada
            ? html` <span class="c-chat-editado">(Editado)</span>`
            : null}</p>`
        : null}
      ${mensagem.anexo ? html`<${AnexoNaMensagem} anexo=${mensagem.anexo} aoAbrir=${aoAbrirAnexo} />` : null}
    </div>
    ${curtir}
  </article>`;
}

function Lado({ canais, diretas = [], dmDisponivel = false, atual, aoEscolher, admin = false, aoConfigurar, aoNovo, aoNovaConversa, aoRegraDm,
  busca = '', aoBuscar, prazo = null, aoPrazo }) {
  const visiveis = canais;
  const diretasVisiveis = diretas;
  const unidades = [...new Set(canais.map((c) => c.unidade))];
  const varias = unidades.length > 1;
  const grupos = unidades
    .map((unidade) => ({ unidade, nome: canais.find((c) => c.unidade === unidade)?.unidade_nome || unidade, itens: visiveis.filter((c) => c.unidade === unidade) }))
    .filter((g) => g.itens.length);
  return html`<aside class="c-chat-lado" aria-label="Canais">
    <div class="c-chat-lado-cab">
      <label class="c-busca c-com-icone">
        <${Ic} nome="magnifying-glass" />
        <input type="search" class="c-entrada c-entrada--compacta" placeholder="Buscar mensagens" aria-label="Buscar mensagens"
          value=${busca} onInput=${(e) => aoBuscar(e.target.value)}
          onKeyDown=${(e) => { if (e.key === 'Escape') { e.preventDefault(); aoBuscar(''); } }} />
      </label>
    </div>
    <div class="c-chat-lado-corpo">
      ${grupos.length
        ? grupos.flatMap((g) => [
            html`<p key=${`g-${g.unidade}`} class="c-chat-grupo">${varias ? g.nome : 'Canais'}</p>`,
            ...g.itens.map((c) => html`<button key=${c.id} type="button" class="c-chat-item" aria-current=${c.id === atual ? 'true' : null}
                onClick=${() => aoEscolher(c.id)} title=${varias ? `${c.nome} · ${g.nome}` : c.nome}>
                <${Ic} nome=${c.tipo === 'comunicados' ? 'megaphone' : 'chat-text'} />
                <span class="c-chat-item-nome">${c.nome}${varias ? html`<span class="c-chat-item-unidade"> · ${g.nome}</span>` : null}</span>
                ${admin
                  ? html`<span class="c-chat-cfg-engr" title="Configurar canal" aria-hidden="true"
                      onClick=${(e) => { e.stopPropagation(); aoConfigurar(c); }}><${Ic} nome="gear-six" /></span>`
                  : null}
                ${c.nao_lidas ? html`<span class="c-chat-nao-lidas" aria-label=${`${c.nao_lidas} não lidas`}>${c.nao_lidas > 99 ? '99+' : c.nao_lidas}</span>` : null}
              </button>`),
          ])
        : html`<p class="c-chat-grupo">Nenhum canal encontrado.</p>`}
      ${admin
        ? html`<button type="button" class="c-botao c-botao--texto c-botao--compacto c-chat-novo" onClick=${aoNovo}><${Ic} nome="plus" />Novo canal</button>`
        : null}
      ${dmDisponivel || admin
        ? [
            // Quem administra sempre vê o título com a engrenagem (mesmo com a regra "desligada"), para poder religar.
            html`<p key="g-dm" class=${`c-chat-grupo${admin ? ' c-chat-grupo--acao' : ''}`}>Mensagens diretas${admin
              ? html`<button type="button" class="c-chat-cfg-engr" aria-label="Regra da conversa direta" title="Regra da conversa direta"
                  onClick=${aoRegraDm}><${Ic} nome="gear-six" /></button>`
              : null}</p>`,
            ...(dmDisponivel ? diretasVisiveis : []).map((d) => html`<button key=${`dm-${d.id}`} type="button" class="c-chat-item" aria-current=${d.id === atual ? 'true' : null}
                onClick=${() => aoEscolher(d.id)} title=${`${d.nome} · ${d.unidade_nome}`}>
                <span class="c-avatar" aria-hidden="true">${d.pessoa?.iniciais}</span>
                <span class="c-chat-item-nome">${d.nome}</span>
                ${d.nao_lidas ? html`<span class="c-chat-nao-lidas" aria-label=${`${d.nao_lidas} não lidas`}>${d.nao_lidas > 99 ? '99+' : d.nao_lidas}</span>` : null}
              </button>`),
            dmDisponivel
              ? html`<button key="dm-nova" type="button" class="c-botao c-botao--texto c-botao--compacto c-chat-novo" onClick=${aoNovaConversa}>
                  <${Ic} nome="plus" />Nova conversa</button>`
              : null,
          ]
        : null}
      ${prazo
        // Prazo de guarda (Etapa 7, amostra aprovada em 14/11/2026): só aparece para o Administrador (o servidor responde 403 aos demais).
        ? html`<button type="button" class="c-botao c-botao--texto c-botao--compacto c-chat-novo" onClick=${aoPrazo}>
            <${Ic} nome="clock-counter-clockwise" />Prazo de guarda: ${prazo.retencao_meses} meses</button>`
        : null}
    </div>
  </aside>`;
}

function Escrever({ canal, respondendo, aoCancelarResposta, aoEnviar, editando = null, aoCancelarEdicao }) {
  const [texto, setTexto] = useState('');
  const [arquivo, setArquivo] = useState(null);
  const seletor = useRef(null);
  const podeAnexar = canal.permite_anexos !== false && !editando;
  const [enviando, setEnviando] = useState(false);
  const [erro, setErro] = useState('');
  const campo = useRef(null);

  useEffect(() => {
    setTexto('');
    setErro('');
    setArquivo(null);
  }, [canal.id]);

  // Anexo: confere tipo e tamanho aqui (mensagem clara antes de enviar); o servidor confere de novo pelo conteúdo.
  const escolher = (lista) => {
    const escolhido = lista?.[0];
    if (!escolhido || !podeAnexar) return;
    const problema = erroDoArquivo(escolhido);
    setErro(problema);
    setArquivo(problema ? null : escolhido);
    campo.current?.focus();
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
      await aoEnviar(limpo, arquivo);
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
      ? html`<div class="c-chat-respondendo"><${Ic} nome="paperclip" /><b>${arquivo.name}</b> · ${tamanhoLegivel(arquivo.size)}
          <button type="button" class="c-botao c-botao--texto c-botao--icone c-botao--compacto" aria-label="Tirar o anexo" title="Tirar o anexo"
            onClick=${() => setArquivo(null)}><${Ic} nome="x" /></button>
        </div>`
      : null}
    ${erro ? html`<${Faixa} tom="perigo" icone="warning">${erro}</${Faixa}>` : null}
    <textarea ref=${campo} rows="2" placeholder=${`Escreva para ${canal.nome}`} aria-label=${`Mensagem para ${canal.nome}`}
      value=${texto} maxLength=${LIMITE} onInput=${(e) => setTexto(e.target.value)} onKeyDown=${aoTeclar}></textarea>
    <div class="c-chat-escrever-barra">
      ${podeAnexar
        ? html`<button type="button" class="c-botao c-botao--secundario c-botao--compacto" onClick=${() => seletor.current?.click()}>
              <${Ic} nome="paperclip" />Anexar</button>
            <input type="file" hidden accept=${ACEITA} ref=${seletor} aria-label="Escolher arquivo para anexar"
              onChange=${(e) => { escolher(e.target.files); e.target.value = ''; }} />`
        : null}
      <span class="c-ajuda">${tamanho >= AVISO_LIMITE ? `${tamanho} de ${LIMITE} caracteres` : editando ? 'Enter salva · Esc desiste' : 'Enter envia · Shift+Enter quebra a linha'}</span>
      <button type="submit" class="c-botao c-botao--principal c-botao--compacto" disabled=${(!tamanho && !arquivo) || enviando || null}>
        ${editando
          ? html`<${Ic} nome="check" />${enviando ? 'Salvando…' : 'Salvar'}`
          : html`<${Ic} nome="paper-plane-tilt" />${enviando ? 'Enviando…' : 'Enviar'}`}
      </button>
    </div>
  </form>`;
}

function Conversa({ canal, eu, admin = false, aoConfigurar, foco = null }) {
  const [mensagens, setMensagens] = useState([]);
  const [carregando, setCarregando] = useState(true);
  const [temMais, setTemMais] = useState(false);
  const [carregandoAntigas, setCarregandoAntigas] = useState(false);
  const [erro, setErro] = useState('');
  const [respondendo, setRespondendo] = useState(null);
  const [editando, setEditando] = useState(null);
  const [quemLeu, setQuemLeu] = useState(null);
  const [destacada, setDestacada] = useState(null);
  const [temDepois, setTemDepois] = useState(false);
  const [agora, setAgora] = useState(() => Date.now());
  const lista = useRef(null);
  const colarNoFim = useRef(true);
  const ultimaMarcada = useRef(0);

  const marcarLido = (ids) => {
    const maior = Math.max(0, ...ids);
    if (!maior || maior <= ultimaMarcada.current || document.visibilityState !== 'visible') return;
    ultimaMarcada.current = maior;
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
    definirCanalAberto(canal.id);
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
      definirCanalAberto(null);
    };
  }, [canal.id, foco]);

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

  const enviar = async (texto, arquivo = null) => {
    if (arquivo) {
      const nova = await enviarAnexoChat(canal.id, arquivo, texto, respondendo?.id || null);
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
    const nova = await enviarMensagemChat(canal.id, texto, respondendo?.id || null);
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
  return html`<section class="c-chat-centro" aria-label=${`Conversa ${canal.nome}`}>
    <div class="c-chat-cab">
      <${Ic} nome=${direta ? 'user' : canal.tipo === 'comunicados' ? 'megaphone' : 'chat-text'} />
      <h1>${canal.nome}</h1>
      <span class="c-ajuda">${direta ? `Conversa direta${canal.pessoa?.cargo ? ` · ${canal.pessoa.cargo}` : ''} · ${canal.unidade_nome}` : `${canal.unidade_nome} · ${quem} · ${pessoas}`}</span>
      ${admin && !direta
        ? html`<button type="button" class="c-botao c-botao--texto c-botao--icone c-botao--compacto c-chat-cab-cfg" aria-label=${`Configurar o canal ${canal.nome}`}
            title="Configurar canal" onClick=${() => aoConfigurar(canal)}><${Ic} nome="gear-six" /></button>`
        : null}
    </div>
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
                aoQuemLeu=${comunicados && (minha || admin) ? setQuemLeu : null} destaque=${destacada === m.id} />`);
              return itens;
            })}
          `}
    </div>
    ${canal.pode_enviar
      ? html`<${Escrever} canal=${canal} respondendo=${respondendo} aoCancelarResposta=${() => setRespondendo(null)} aoEnviar=${enviar}
          editando=${editando} aoCancelarEdicao=${() => setEditando(null)} />`
      : html`<div class="c-faixa c-faixa--informacao c-chat-so-le" role="status"><${Ic} nome="info" /><div class="c-faixa-txt"><p>Neste canal você só lê.</p></div></div>`}
    ${quemLeu ? html`<${QuemLeu} mensagem=${quemLeu} canal=${canal} aoFechar=${() => setQuemLeu(null)} />` : null}
  </section>`;
}

export function TelaChat({ admin = false }) {
  const chat = useChatEstado();
  const [atual, setAtual] = useState(null);
  const [config, setConfig] = useState(null); // { canal } para editar, { canal: null } para novo
  const [novaConversa, setNovaConversa] = useState(false);
  const [regraDm, setRegraDm] = useState(false);
  const [prazo, setPrazo] = useState(null); // config do prazo de guarda; null = não é Administrador
  const [abrirPrazo, setAbrirPrazo] = useState(false);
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
  useEffect(() => {
    if (!admin) return;
    obterRetencaoChat().then(setPrazo).catch(() => setPrazo(null));
  }, [admin]);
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
  const aoSalvarCanal = async (salvo) => {
    setConfig(null);
    await recarregarCanais();
    if (salvo && !salvo.arquivado) setAtual(salvo.id);
  };
  return html`<div class="c-chat">
    <${Lado} canais=${chat.canais} diretas=${chat.diretas} dmDisponivel=${chat.dmDisponivel} atual=${atual}
      aoEscolher=${(id) => { setFoco(null); setBusca(''); setAtual(id); }} admin=${admin} busca=${busca} aoBuscar=${setBusca}
      aoConfigurar=${(c) => setConfig({ canal: c })} aoNovo=${() => setConfig({ canal: null })} aoNovaConversa=${() => setNovaConversa(true)}
      aoRegraDm=${() => setRegraDm(true)} prazo=${prazo} aoPrazo=${() => setAbrirPrazo(true)} />
    ${termo
      ? html`<${ResultadosBusca} termo=${termo} aoFechar=${() => setBusca('')}
          aoIr=${(r) => { setFoco({ canal: r.canal.id, id: r.id }); setAtual(r.canal.id); setBusca(''); }} />`
      : canal
        ? html`<${Conversa} key=${`${canal.id}-${foco && foco.canal === canal.id ? foco.id : ''}`} canal=${canal} eu=${chat.eu} admin=${admin}
            aoConfigurar=${(c) => setConfig({ canal: c })} foco=${foco && foco.canal === canal.id ? foco.id : null} />`
        : null}
    ${novaConversa ? html`<${NovaConversa} aoFechar=${() => setNovaConversa(false)} aoAbrir=${aoAbrirConversa} />` : null}
    ${regraDm
      ? html`<${RegraConversaDireta} unidadeInicial=${canal?.unidade || ''} aoFechar=${() => setRegraDm(false)}
          aoSalvar=${async () => { setRegraDm(false); await recarregarCanais(); }} />`
      : null}
    ${abrirPrazo
      ? html`<${PrazoGuarda} inicial=${prazo} aoFechar=${() => setAbrirPrazo(false)}
          aoSalvar=${async () => { setAbrirPrazo(false); setPrazo(await obterRetencaoChat().catch(() => prazo)); }} />`
      : null}
    ${config
      ? html`<${ConfigurarCanal} canal=${config.canal} unidadeInicial=${canal?.unidade || ''} aoFechar=${() => setConfig(null)} aoSalvar=${aoSalvarCanal} />`
      : null}
  </div>`;
}

// Tela "Chat" dentro da moldura do Conecta (mesmo topo das outras telas).
export function TelaChatPagina({ controlador }) {
  return html`<${PainelRh} screenId="screen-chat" navAtiva="screen-chat" subtituloMarca="Chat" placeholderBusca="Buscar no Conecta" controlador=${controlador}>
    <${TelaChat} admin=${Boolean(controlador?.possuiPermissao?.('chat.administrar'))} />
  </${PainelRh}>`;
}

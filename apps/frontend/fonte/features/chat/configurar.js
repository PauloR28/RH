import { html, useEffect, useMemo, useRef, useState } from '../../infraestrutura-react.js';
import { Esqueleto, Ic, Janela, Segmento } from '../../ui/components/ds.js?v=20261208-treinamento-provas';
import { arquivarCanalChat, criarCanalChat, editarCanalChat, listarCanaisAdminChat, listarUnidadesAdminChat } from '../../services/api/chat.js?v=20261208-treinamento-provas';

// Configurar canal (Etapa 2, tela aprovada pelo Paulo em 13/11/2026). Abre para quem administra o Chat, para
// quem tem "Criar canal" e para quem edita o canal que criou. O servidor confere tudo de novo (escopo da Unidade, função
// ligada, dono, perfis, regras do Geral); aqui só montamos o pedido.

const TODOS = 'todos';
const ALGUNS = 'alguns';

// "Só estes perfis" (visual aprovado em 30/11/2026): seleção múltipla compacta. O botão mostra o resumo e abre a lista
// de caixas logo abaixo (no fluxo da janela, não por cima); Esc ou clique fora fecham e o foco volta ao botão.
function resumoPerfis(nomes) {
  if (!nomes.length) return 'Selecione…';
  if (nomes.length <= 2) return nomes.join(', ');
  return `${nomes.slice(0, 2).join(', ')} e mais ${nomes.length - 2}`;
}

function SelecaoPerfis({ perfis, marcados, aoMudar, rotulo }) {
  const [aberta, setAberta] = useState(false);
  const caixa = useRef(null);
  const botao = useRef(null);
  const fechar = (devolverFoco = true) => {
    setAberta(false);
    if (devolverFoco) botao.current?.focus();
  };
  useEffect(() => {
    if (!aberta) return undefined;
    const fora = (e) => { if (caixa.current && !caixa.current.contains(e.target)) setAberta(false); };
    document.addEventListener('mousedown', fora);
    return () => document.removeEventListener('mousedown', fora);
  }, [aberta]);
  // Esc com a lista aberta fecha só a lista (a janela de configurar continua aberta).
  const aoTeclar = (e) => {
    if (e.key !== 'Escape' || !aberta) return;
    e.preventDefault();
    e.stopPropagation();
    e.nativeEvent?.stopImmediatePropagation?.();
    fechar();
  };
  const nomes = perfis.filter((p) => marcados.has(p.id)).map((p) => p.nome);
  return html`<div class="c-chat-selecao" ref=${caixa} onKeyDown=${aoTeclar}>
    <button type="button" class="c-entrada c-chat-selecao-botao" ref=${botao} aria-haspopup="true" aria-expanded=${aberta ? 'true' : 'false'}
      aria-label=${`${rotulo}: ${resumoPerfis(nomes)}`} onClick=${() => setAberta(!aberta)}>
      <span class=${nomes.length ? '' : 'c-chat-selecao-vazio'}>${resumoPerfis(nomes)}</span><${Ic} nome="caret-down" /></button>
    ${aberta
      ? html`<div class="c-menu c-menu--colunas c-chat-selecao-menu" role="group" aria-label=${rotulo}>
          ${perfis.map((p) => html`<label key=${p.id} class="c-menu-item">
            <input type="checkbox" checked=${marcados.has(p.id)}
              onChange=${(e) => { const novo = new Set(marcados); if (e.target.checked) novo.add(p.id); else novo.delete(p.id); aoMudar(novo); }} />
            ${p.nome}
          </label>`)}
        </div>`
      : null}
  </div>`;
}

function Opcoes({ nome, valor, aoMudar, opcoes }) {
  return html`<div class="c-chat-cfg-opcoes" role="radiogroup">
    ${opcoes.map(([v, rotulo]) => html`<label key=${v} class="c-marcar">
      <input type="radio" name=${nome} value=${v} checked=${valor === v} onChange=${() => aoMudar(v)} />${rotulo}
    </label>`)}
  </div>`;
}

const ids = (lista) => new Set((lista || []).map((p) => p.id));
const soma = (porPerfil, perfis) => [...perfis].reduce((t, p) => t + (Number(porPerfil[p]) || 0), 0);

export function ConfigurarCanal({ canal = null, unidadeInicial = '', aoFechar, aoSalvar }) {
  const editando = Boolean(canal);
  const geral = Boolean(canal?.padrao);
  const [unidades, setUnidades] = useState(null);
  const [unidade, setUnidade] = useState(canal?.unidade || unidadeInicial || '');
  const [dadosUnidade, setDadosUnidade] = useState(null);
  const [nome, setNome] = useState(canal?.nome || '');
  const [tipo, setTipo] = useState(canal?.tipo || 'conversa');
  const [veModo, setVeModo] = useState(canal?.quem_ve ? ALGUNS : TODOS);
  const [veQuem, setVeQuem] = useState(ids(canal?.quem_ve));
  const [enviaModo, setEnviaModo] = useState(canal?.quem_envia ? ALGUNS : TODOS);
  const [enviaQuem, setEnviaQuem] = useState(ids(canal?.quem_envia));
  const [anexos, setAnexos] = useState(canal ? canal.permite_anexos !== false : true);
  const [erro, setErro] = useState('');
  const [salvando, setSalvando] = useState(false);
  const [confirmarArquivo, setConfirmarArquivo] = useState(false);

  useEffect(() => {
    listarUnidadesAdminChat()
      .then((r) => {
        setUnidades(r.unidades || []);
        if (!unidade && r.unidades?.length) setUnidade(r.unidades[0].chave);
      })
      .catch((e) => setErro(e?.message || 'Não foi possível carregar as Unidades.'));
  }, []);
  useEffect(() => {
    if (!unidade) return;
    setDadosUnidade(null);
    listarCanaisAdminChat(unidade).then(setDadosUnidade).catch((e) => setErro(e?.message || 'Não foi possível carregar os perfis.'));
  }, [unidade]);

  // Comunicados: alguém precisa enviar; o Geral é sempre conversa em que todos enviam.
  const mudarTipo = (novo) => {
    setTipo(novo);
    if (novo === 'comunicados') setEnviaModo(ALGUNS);
  };
  const perfis = dadosUnidade?.perfis || [];
  const porPerfil = dadosUnidade?.pessoas_por_perfil || {};
  const veem = veModo === TODOS ? new Set(Object.keys(porPerfil)) : veQuem;
  const enviam = enviaModo === TODOS ? veem : new Set([...enviaQuem].filter((p) => veem.has(p)));
  const resumo = useMemo(() => {
    const n = soma(porPerfil, veem);
    const m = soma(porPerfil, enviam);
    const pessoas = (x) => (x === 1 ? '1 pessoa' : `${x} pessoas`);
    const envio = m >= n ? 'Todas enviam.' : `${m} ${m === 1 ? 'envia' : 'enviam'} e as outras só leem.`;
    return `${pessoas(n)} ${n === 1 ? 'vê' : 'veem'} o canal. ${envio} Anexos ${anexos ? 'permitidos' : 'não permitidos'}.`;
  }, [porPerfil, veModo, veQuem, enviaModo, enviaQuem, anexos]);

  const corpo = () => ({
    nome: nome.trim(),
    tipo,
    quem_ve: veModo === TODOS ? null : [...veQuem],
    quem_envia: enviaModo === TODOS ? null : [...enviaQuem],
    permite_anexos: anexos,
  });
  const salvar = async (evento) => {
    evento?.preventDefault();
    setErro('');
    if (!geral && !nome.trim()) { setErro('Dê um nome ao canal.'); return; }
    if (veModo === ALGUNS && !veQuem.size) { setErro('Escolha ao menos um perfil em "Quem vê o canal".'); return; }
    if (enviaModo === ALGUNS && !enviaQuem.size) { setErro('Escolha ao menos um perfil em "Quem envia".'); return; }
    setSalvando(true);
    try {
      const salvo = editando ? await editarCanalChat(canal.id, corpo()) : await criarCanalChat({ ...corpo(), unidade });
      aoSalvar?.(salvo);
    } catch (e) {
      setErro(e?.message || 'Não foi possível salvar o canal.');
      setSalvando(false);
    }
  };
  const arquivar = async () => {
    setSalvando(true);
    setErro('');
    try {
      aoSalvar?.(await arquivarCanalChat(canal.id));
    } catch (e) {
      setErro(e?.message || 'Não foi possível arquivar o canal.');
      setSalvando(false);
      setConfirmarArquivo(false);
    }
  };

  const rodape = confirmarArquivo
    ? html`<span class="c-esq"><span class="c-ajuda">Arquivar "${canal.nome}"? Ele some da lista; as mensagens ficam guardadas.</span></span>
        <button type="button" class="c-botao c-botao--secundario" onClick=${() => setConfirmarArquivo(false)}>Voltar</button>
        <button type="button" class="c-botao c-botao--principal" disabled=${salvando || null} onClick=${arquivar}><${Ic} nome="tray-arrow-down" />${salvando ? 'Arquivando…' : 'Arquivar'}</button>`
    : html`${editando && !geral && !canal.arquivado
        ? html`<span class="c-esq"><button type="button" class="c-botao c-botao--texto" onClick=${() => setConfirmarArquivo(true)}><${Ic} nome="tray-arrow-down" />Arquivar canal</button></span>`
        : null}
        <button type="button" class="c-botao c-botao--secundario" onClick=${aoFechar}>Cancelar</button>
        <button type="submit" form="c-chat-cfg-form" class="c-botao c-botao--principal" disabled=${salvando || !dadosUnidade || null}><${Ic} nome="check" />${salvando ? 'Salvando…' : 'Salvar'}</button>`;

  return html`<${Janela} titulo=${editando ? 'Editar canal' : 'Novo canal'} onClose=${aoFechar} rodape=${rodape}>
    <form id="c-chat-cfg-form" class="c-janela-corpo c-chat-cfg" noValidate onSubmit=${salvar}>
      <div class="c-chat-cfg-linha">
        <label class="c-campo c-cheio">
          <span class="c-rotulo">Nome do canal</span>
          <input class="c-entrada" value=${nome} maxLength="80" disabled=${geral || null} onInput=${(e) => setNome(e.target.value)}
            placeholder="Ex.: Avisos da escala" />
          ${geral ? html`<span class="c-ajuda">O Geral é de todos da Unidade: não muda de nome.</span>` : null}
        </label>
        <label class="c-campo c-chat-cfg-unidade">
          <span class="c-rotulo">Unidade</span>
          ${editando
            ? html`<input class="c-entrada" value=${canal.unidade_nome || canal.unidade} disabled />`
            : html`<select class="c-entrada" value=${unidade} onChange=${(e) => setUnidade(e.target.value)}>
                ${(unidades || []).map((u) => html`<option key=${u.chave} value=${u.chave}>${u.nome}</option>`)}
              </select>`}
        </label>
      </div>

      <div class="c-campo">
        <span class="c-rotulo">Tipo</span>
        ${geral
          ? html`<span class="c-ajuda">Conversa. O Geral não muda de tipo.</span>`
          : html`<${Segmento} rotulo="Tipo do canal" valor=${tipo} aoMudar=${mudarTipo}
              opcoes=${[['conversa', html`<${Ic} nome="chat-text" />Conversa`], ['comunicados', html`<${Ic} nome="megaphone" />Comunicados`]]} />`}
        ${geral ? null : html`<span class="c-ajuda">Comunicados: cada mensagem pede confirmação de leitura (curtir).</span>`}
      </div>

      <div class="c-campo">
        <span class="c-rotulo">Quem vê o canal</span>
        ${geral
          ? html`<span class="c-ajuda">Todos da Unidade.</span>`
          : html`<${Opcoes} nome="chat-ve" valor=${veModo} aoMudar=${setVeModo} opcoes=${[[TODOS, 'Todos da Unidade'], [ALGUNS, 'Só estes perfis']]} />
              ${veModo === ALGUNS ? html`<${SelecaoPerfis} perfis=${perfis} marcados=${veQuem} aoMudar=${setVeQuem} rotulo="Perfis que veem o canal" />` : null}`}
        <span class="c-ajuda">Quem não está aqui nem enxerga o canal na lista.</span>
      </div>

      <div class="c-campo">
        <span class="c-rotulo">${tipo === 'comunicados' && !geral ? 'Quem envia · Só estes perfis' : 'Quem envia'}</span>
        ${geral
          ? html`<span class="c-ajuda">Todos que veem. O Geral não vira só-leitura.</span>`
          : html`${tipo === 'comunicados'
                ? null /* uma opção só: vira texto no rótulo, sem rádio sozinho */
                : html`<${Opcoes} nome="chat-envia" valor=${enviaModo} aoMudar=${setEnviaModo}
                    opcoes=${[[TODOS, 'Todos que veem'], [ALGUNS, 'Só estes perfis (os outros só leem)']]} />`}
              ${enviaModo === ALGUNS
                ? html`<${SelecaoPerfis} perfis=${veModo === ALGUNS ? perfis.filter((p) => veQuem.has(p.id)) : perfis} marcados=${enviaQuem}
                    aoMudar=${setEnviaQuem} rotulo="Perfis que enviam" />`
                : null}
              ${tipo === 'comunicados' ? html`<span class="c-ajuda">Os outros só leem.</span>` : null}`}
      </div>

      <div class="c-campo">
        <span class="c-rotulo">Anexos</span>
        <label class="c-interruptor"><input type="checkbox" role="switch" checked=${anexos} onChange=${(e) => setAnexos(e.target.checked)} />Permitir imagens, PDF e DOC</label>
        <span class="c-ajuda">Desligado: o botão Anexar some neste canal.</span>
      </div>

      ${dadosUnidade
        ? html`<div class="c-faixa c-faixa--informacao" role="status"><${Ic} nome="info" /><div class="c-faixa-txt"><p>${resumo}</p></div></div>`
        : html`<${Esqueleto} linhas=${2} />`}
      ${erro ? html`<div class="c-faixa c-faixa--perigo" role="alert"><${Ic} nome="warning" /><div class="c-faixa-txt"><p>${erro}</p></div></div>` : null}
    </form>
  </${Janela}>`;
}

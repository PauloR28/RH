import { html, useEffect, useMemo, useState } from '../../infraestrutura-react.js';
import { Esqueleto, Ic, Janela, Segmento } from '../../ui/components/ds.js?v=20261213-chat-encerrar';
import { PessoasDoCanal, SelecaoQuem, alcanca, daLista, total } from './quem.js?v=20261213-chat-encerrar';
import { arquivarCanalChat, criarCanalChat, editarCanalChat, listarCanaisAdminChat, listarUnidadesAdminChat } from '../../services/api/chat.js?v=20261213-chat-encerrar';

// Configurar canal (Etapa 2, tela aprovada pelo Paulo em 13/11/2026). Abre para quem administra o Chat, para
// quem tem "Criar canal" e para quem edita o canal que criou. O servidor confere tudo de novo (escopo da Unidade, função
// ligada, dono, perfis, regras do Geral); aqui só montamos o pedido.

const TODOS = 'todos';
const ALGUNS = 'alguns';

function Opcoes({ nome, valor, aoMudar, opcoes }) {
  return html`<div class="c-chat-cfg-opcoes" role="radiogroup">
    ${opcoes.map(([v, rotulo]) => html`<label key=${v} class="c-marcar">
      <input type="radio" name=${nome} value=${v} checked=${valor === v} onChange=${() => aoMudar(v)} />${rotulo}
    </label>`)}
  </div>`;
}


export function ConfigurarCanal({ canal = null, unidadeInicial = '', aoFechar, aoSalvar }) {
  const editando = Boolean(canal);
  const geral = Boolean(canal?.padrao);
  const [unidades, setUnidades] = useState(null);
  const [unidade, setUnidade] = useState(canal?.unidade || unidadeInicial || '');
  const [dadosUnidade, setDadosUnidade] = useState(null);
  const [nome, setNome] = useState(canal?.nome || '');
  const [tipo, setTipo] = useState(canal?.tipo || 'conversa');
  const [veModo, setVeModo] = useState(canal?.quem_ve ? ALGUNS : TODOS);
  const [ve, setVe] = useState(daLista(canal?.quem_ve, canal?.ve_pessoas, canal?.ve_equipes));
  const [enviaModo, setEnviaModo] = useState(canal?.quem_envia ? ALGUNS : TODOS);
  const [envia, setEnvia] = useState(daLista(canal?.quem_envia, canal?.envia_pessoas, canal?.envia_equipes));
  const [verPessoas, setVerPessoas] = useState(false);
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
  const pessoasUnidade = dadosUnidade?.pessoas || [];
  const equipesUnidade = dadosUnidade?.equipes || [];
  // Quem pode ser escolhido para ENVIAR: só quem já vê o canal (cargos, equipes e pessoas dentro de "Quem vê").
  const veemLista = veModo === TODOS ? pessoasUnidade : pessoasUnidade.filter((p) => alcanca(ve, p));
  const opcoesEnvia = veModo === TODOS
    ? { pessoas: pessoasUnidade, perfis, equipes: equipesUnidade }
    : { pessoas: veemLista, perfis: perfis.filter((p) => ve.perfis.has(p.id)), equipes: equipesUnidade.filter((e) => ve.equipes.has(e.id)) };
  const enviamLista = enviaModo === TODOS ? veemLista : veemLista.filter((p) => alcanca(envia, p));
  const resumo = useMemo(() => {
    const n = veemLista.length;
    const m = enviamLista.length;
    const pessoas = (x) => (x === 1 ? '1 pessoa' : `${x} pessoas`);
    const envio = m >= n ? 'Todas enviam.' : `${m} ${m === 1 ? 'envia' : 'enviam'} e as outras só leem.`;
    return `${pessoas(n)} ${n === 1 ? 'vê' : 'veem'} o canal. ${envio} Anexos ${anexos ? 'permitidos' : 'não permitidos'}.`;
  }, [veemLista.length, enviamLista.length, anexos]);

  const lista = (q) => ({ perfis: [...q.perfis], pessoas: [...q.pessoas], equipes: [...q.equipes] });
  const corpo = () => ({
    nome: nome.trim(),
    tipo,
    quem_ve: veModo === TODOS ? null : lista(ve).perfis,
    ve_pessoas: veModo === TODOS ? [] : lista(ve).pessoas,
    ve_equipes: veModo === TODOS ? [] : lista(ve).equipes,
    quem_envia: enviaModo === TODOS ? null : lista(envia).perfis,
    envia_pessoas: enviaModo === TODOS ? [] : lista(envia).pessoas,
    envia_equipes: enviaModo === TODOS ? [] : lista(envia).equipes,
    permite_anexos: anexos,
  });
  const salvar = async (evento) => {
    evento?.preventDefault();
    setErro('');
    if (!nome.trim()) { setErro('Dê um nome ao canal.'); return; }
    if (veModo === ALGUNS && !total(ve)) { setErro('Escolha ao menos uma pessoa, um cargo ou uma equipe em "Quem vê o canal".'); return; }
    if (enviaModo === ALGUNS && !total(envia)) { setErro('Escolha ao menos uma pessoa, um cargo ou uma equipe em "Quem envia".'); return; }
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
          <input class="c-entrada" value=${nome} maxLength="80" onInput=${(e) => setNome(e.target.value)}
            placeholder="Ex.: Avisos da escala" />
          ${geral ? html`<span class="c-ajuda">Este é o canal geral da Unidade: pode ser editado, mas não arquivado.</span>` : null}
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
        <${Segmento} rotulo="Tipo do canal" valor=${tipo} aoMudar=${mudarTipo}
          opcoes=${[['conversa', html`<${Ic} nome="chat-text" />Conversa`], ['comunicados', html`<${Ic} nome="megaphone" />Comunicados`]]} />
        <span class="c-ajuda">Comunicados: cada mensagem pede confirmação de leitura (curtir).</span>
      </div>

      <div class="c-campo">
        <span class="c-rotulo">Quem vê o canal</span>
        <${Opcoes} nome="chat-ve" valor=${veModo} aoMudar=${setVeModo} opcoes=${[[TODOS, 'Todos da operação'], [ALGUNS, 'Só quem eu escolher']]} />
        ${veModo === ALGUNS ? html`<${SelecaoQuem} rotulo="Quem vê o canal" escolha=${ve} aoMudar=${setVe} pessoas=${pessoasUnidade} perfis=${perfis} equipes=${equipesUnidade} />` : null}
        <span class="c-ajuda">Quem não está aqui nem enxerga o canal na lista.</span>
      </div>

      <div class="c-campo">
        <span class="c-rotulo">${tipo === 'comunicados' ? 'Quem envia · só quem eu escolher' : 'Quem envia'}</span>
        ${tipo === 'comunicados'
          ? null /* uma opção só: vira texto no rótulo, sem rádio sozinho */
          : html`<${Opcoes} nome="chat-envia" valor=${enviaModo} aoMudar=${setEnviaModo}
              opcoes=${[[TODOS, 'Todos que veem'], [ALGUNS, 'Só quem eu escolher (os outros só leem)']]} />`}
        ${enviaModo === ALGUNS
          ? html`<${SelecaoQuem} rotulo="Quem envia" escolha=${envia} aoMudar=${setEnvia} pessoas=${opcoesEnvia.pessoas} perfis=${opcoesEnvia.perfis} equipes=${opcoesEnvia.equipes} />`
          : null}
        ${tipo === 'comunicados' ? html`<span class="c-ajuda">Os outros só leem.</span>` : null}
      </div>

      <div class="c-campo">
        <span class="c-rotulo">Anexos</span>
        <label class="c-interruptor"><input type="checkbox" role="switch" checked=${anexos} onChange=${(e) => setAnexos(e.target.checked)} />Permitir imagens, PDF e DOC</label>
        <span class="c-ajuda">Desligado: o botão Anexar some neste canal.</span>
      </div>

      ${editando
        ? html`<div class="c-campo">
            <button type="button" class="c-botao c-botao--texto c-botao--compacto" aria-expanded=${verPessoas ? 'true' : 'false'} onClick=${() => setVerPessoas(!verPessoas)}>
              <${Ic} nome="users" />${verPessoas ? 'Esconder pessoas do canal' : 'Ver pessoas do canal'}</button>
            ${verPessoas
              ? html`<${PessoasDoCanal} canal=${canal} aoMudou=${(id) => { setVe((q) => ({ ...q, pessoas: new Set([...q.pessoas].filter((x) => x !== id)) })); setEnvia((q) => ({ ...q, pessoas: new Set([...q.pessoas].filter((x) => x !== id)) })); }} />`
              : null}</div>`
        : null}
      ${dadosUnidade
        ? html`<div class="c-faixa c-faixa--informacao" role="status"><${Ic} nome="info" /><div class="c-faixa-txt"><p>${resumo}</p></div></div>`
        : html`<${Esqueleto} linhas=${2} />`}
      ${erro ? html`<div class="c-faixa c-faixa--perigo" role="alert"><${Ic} nome="warning" /><div class="c-faixa-txt"><p>${erro}</p></div></div>` : null}
    </form>
  </${Janela}>`;
}

import { html, useEffect, useMemo, useState } from '../../infraestrutura-react.js';
import { Esqueleto, Ic, Janela } from '../../ui/components/ds.js?v=20261229-chat-diretas';
import { listarPessoasDoCanalChat, tirarPessoaDoCanalChat } from '../../services/api/chat.js?v=20261229-chat-diretas';

// "Só quem eu escolher" (amostra aprovada pelo Paulo em 13/12/2026): 3 abas (Pessoas da operação, Cargos, Equipes) com
// etiquetas embaixo. Vê/envia quem tem QUALQUER um dos três. O servidor confere tudo de novo (operação, escopo, quem envia ⊆ quem vê).

export const vazio = () => ({ perfis: new Set(), pessoas: new Set(), equipes: new Set() });
export const daLista = (perfis, pessoas, equipes) => ({
  perfis: new Set((perfis || []).map((p) => p.id)), pessoas: new Set(pessoas || []), equipes: new Set(equipes || []),
});
export const total = (q) => q.perfis.size + q.pessoas.size + q.equipes.size;
export const alcanca = (q, pessoa) => q.perfis.has(pessoa.perfil) || q.pessoas.has(pessoa.id) || (pessoa.equipe != null && q.equipes.has(pessoa.equipe));

const alternar = (conjunto, valor, ligado) => { const novo = new Set(conjunto); if (ligado) novo.add(valor); else novo.delete(valor); return novo; };

export function SelecaoQuem({ rotulo, escolha, aoMudar, pessoas, perfis, equipes, semEquipes = false }) {
  const [aba, setAba] = useState('p');
  const [busca, setBusca] = useState('');
  const termo = busca.trim().toLowerCase();
  const visiveis = useMemo(() => pessoas.filter((p) => !termo || p.nome.toLowerCase().includes(termo)), [pessoas, termo]);
  const abas = [['p', 'Pessoas', escolha.pessoas.size], ['c', 'Cargos', escolha.perfis.size], ...(semEquipes ? [] : [['e', 'Equipes', escolha.equipes.size]])];
  const mudar = (campo, valor, ligado) => aoMudar({ ...escolha, [campo]: alternar(escolha[campo], valor, ligado) });
  const nomePessoa = (id) => pessoas.find((p) => p.id === id)?.nome || `Pessoa ${id}`;
  const etiquetas = [
    ...[...escolha.pessoas].map((id) => ({ chave: `p${id}`, rotulo: nomePessoa(id), icone: '', tirar: () => mudar('pessoas', id, false) })),
    ...[...escolha.perfis].map((id) => ({ chave: `c${id}`, rotulo: perfis.find((x) => x.id === id)?.nome || id, icone: 'user', tirar: () => mudar('perfis', id, false) })),
    ...[...escolha.equipes].map((id) => ({ chave: `e${id}`, rotulo: equipes.find((x) => x.id === id)?.nome || `Equipe ${id}`, icone: 'users', tirar: () => mudar('equipes', id, false) })),
  ];
  return html`<div class="c-chat-selecao" role="group" aria-label=${rotulo}>
    <div class="c-abas" role="tablist">
      ${abas.map(([id, r, n]) => html`<button key=${id} class="c-aba" role="tab" type="button" aria-selected=${aba === id ? 'true' : 'false'} onClick=${() => setAba(id)}>
        ${r} <span class="c-conta">${n}</span></button>`)}
    </div>
    ${aba === 'p'
      ? html`<label class="c-com-icone c-busca c-chat-quem-busca"><${Ic} nome="magnifying-glass" />
          <input class="c-entrada c-entrada--compacta" type="search" placeholder="Buscar pessoa da operação" aria-label="Buscar pessoa" value=${busca}
            onInput=${(e) => setBusca(e.target.value)} /></label>
        <div class="c-menu c-menu--colunas c-chat-selecao-menu">
          ${visiveis.length ? visiveis.map((p) => html`<label key=${p.id} class="c-menu-item">
            <input type="checkbox" checked=${escolha.pessoas.has(p.id)} onChange=${(e) => mudar('pessoas', p.id, e.target.checked)} />
            <b>${p.nome}</b> <span class="c-ajuda">${p.cargo || p.perfil}${p.equipe_nome ? ` · ${p.equipe_nome}` : ''}</span></label>`)
            : html`<span class="c-ajuda c-chat-quem-vazio">Ninguém encontrado.</span>`}
        </div>`
      : aba === 'c'
        ? html`<div class="c-menu c-menu--colunas c-chat-selecao-menu">
            ${perfis.map((p) => html`<label key=${p.id} class="c-menu-item"><input type="checkbox" checked=${escolha.perfis.has(p.id)}
              onChange=${(e) => mudar('perfis', p.id, e.target.checked)} />${p.nome}</label>`)}
          </div>
          <span class="c-ajuda">Só aparecem os cargos que existem nesta operação, mais o Administrador.</span>`
        : html`<div class="c-menu c-menu--colunas c-chat-selecao-menu">
            ${equipes.length ? equipes.map((e2) => html`<label key=${e2.id} class="c-menu-item"><input type="checkbox" checked=${escolha.equipes.has(e2.id)}
              onChange=${(e) => mudar('equipes', e2.id, e.target.checked)} />${e2.nome} <span class="c-ajuda">(${e2.pessoas} ${e2.pessoas === 1 ? 'pessoa' : 'pessoas'})</span></label>`)
              : html`<span class="c-ajuda c-chat-quem-vazio">Esta operação não tem equipes.</span>`}
          </div>`}
    ${etiquetas.length
      ? html`<div class="c-chat-quem-etiquetas">${etiquetas.map((t) => html`<span key=${t.chave} class="c-selo c-selo--neutro">${t.icone ? html`<${Ic} nome=${t.icone} />` : null}${t.rotulo}
          <button type="button" class="c-botao c-botao--texto c-botao--icone c-chat-quem-tirar" aria-label=${`Tirar ${t.rotulo}`} onClick=${t.tirar}><${Ic} nome="x" /></button></span>`)}</div>`
      : null}
  </div>`;
}

// Tabela "Pessoas do canal": quem vê agora e como entrou. "Tirar do canal" só para quem foi escolhido pelo nome.
export function PessoasDoCanal({ canal, aoMudou }) {
  const [dados, setDados] = useState(null);
  const [erro, setErro] = useState('');
  const [tirar, setTirar] = useState(null);
  const [ocupado, setOcupado] = useState(false);
  const carregar = () => listarPessoasDoCanalChat(canal.id).then((r) => { setDados(r); setErro(''); }).catch((e) => setErro(e?.message || 'Não foi possível listar as pessoas.'));
  useEffect(() => { carregar(); }, [canal.id]);
  const confirmar = async () => {
    setOcupado(true);
    try { await tirarPessoaDoCanalChat(canal.id, tirar.id); setTirar(null); aoMudou?.(tirar.id); await carregar(); } catch (e) { setErro(e?.message || 'Não foi possível tirar a pessoa.'); setTirar(null); }
    setOcupado(false);
  };
  if (erro && !dados) return html`<div class="c-faixa c-faixa--perigo" role="alert"><${Ic} nome="warning" /><div class="c-faixa-txt"><p>${erro}</p></div></div>`;
  if (!dados) return html`<${Esqueleto} linhas=${3} />`;
  return html`<div class="c-tabela-caixa c-chat-quem-lista">
    ${erro ? html`<div class="c-faixa c-faixa--perigo" role="alert"><${Ic} nome="warning" /><div class="c-faixa-txt"><p>${erro}</p></div></div>` : null}
    <table class="c-tabela c-tabela--compacta">
      <thead><tr><th>Pessoa</th><th>Como entrou</th><th>Envia?</th><th class="c-acoes"></th></tr></thead>
      <tbody>${dados.pessoas.map((p) => html`<tr key=${p.id}>
        <td data-papel="titulo"><b>${p.nome}</b></td><td>${p.como}</td><td>${p.envia ? 'Envia' : 'Só lê'}</td>
        <td class="c-acoes" data-papel="acoes">${p.pode_tirar
          ? html`<button type="button" class="c-botao c-botao--texto c-botao--compacto" onClick=${() => setTirar(p)}><${Ic} nome="x" />Tirar do canal</button>` : null}</td>
      </tr>`)}</tbody>
    </table>
    ${dados.pessoas.length ? null : html`<p class="c-ajuda">Ninguém vê este canal ainda.</p>`}
    ${tirar
      ? html`<${Janela} titulo=${`Tirar ${tirar.nome} do canal?`} tamanho="pequena" onClose=${() => setTirar(null)}
          rodape=${html`<button type="button" class="c-botao c-botao--secundario" onClick=${() => setTirar(null)}>Voltar</button>
            <button type="button" class="c-botao c-botao--principal" disabled=${ocupado || null} onClick=${confirmar}><${Ic} nome="x" />Tirar do canal</button>`}>
          <div class="c-janela-corpo"><p><b>${tirar.nome}</b> não vai mais ver o canal <b>${dados.nome}</b>: ele some da lista dela na hora. As mensagens antigas continuam guardadas para quem está no canal.</p>
            <p class="c-ajuda">Para voltar, é só adicionar a pessoa de novo.</p></div>
        </${Janela}>`
      : null}
  </div>`;
}

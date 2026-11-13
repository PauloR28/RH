import { html, useEffect, useState } from '../../infraestrutura-react.js';
import { Esqueleto, Estado, Ic, Janela } from '../../ui/components/ds.js?v=20261106-wfm';
import { abrirDmChat, listarPessoasDmChat } from '../../services/api/chat.js';

// Nova conversa direta (Etapa 4): lista simples das pessoas com quem a regra da Unidade permite conversar
// (so_supervisor, livre). Só peças já aprovadas: janela do DS e itens da faixa do chat (avatar, nome, cargo).

export function NovaConversa({ aoFechar, aoAbrir }) {
  const [pessoas, setPessoas] = useState(null);
  const [busca, setBusca] = useState('');
  const [erro, setErro] = useState('');
  const [abrindo, setAbrindo] = useState(null);

  useEffect(() => {
    listarPessoasDmChat()
      .then((r) => setPessoas(r.pessoas || []))
      .catch((e) => setErro(e?.message || 'Não foi possível carregar as pessoas.'));
  }, []);

  const termo = busca.trim().toLowerCase();
  const lista = (pessoas || []).filter((p) => !termo || `${p.nome} ${p.cargo} ${p.unidade_nome}`.toLowerCase().includes(termo));
  const abrir = async (pessoa) => {
    setAbrindo(pessoa.id);
    setErro('');
    try {
      aoAbrir(await abrirDmChat(pessoa.id, pessoa.unidade));
    } catch (e) {
      setErro(e?.message || 'Não foi possível abrir a conversa.');
      setAbrindo(null);
    }
  };

  return html`<${Janela} titulo="Nova conversa" onClose=${aoFechar}>
    <div class="c-janela-corpo c-chat-cfg">
      <label class="c-busca c-com-icone">
        <${Ic} nome="magnifying-glass" />
        <input type="search" class="c-entrada c-entrada--compacta" placeholder="Buscar pessoa" aria-label="Buscar pessoa"
          value=${busca} onInput=${(e) => setBusca(e.target.value)} />
      </label>
      ${pessoas === null && !erro ? html`<${Esqueleto} linhas=${4} />` : null}
      ${pessoas && !lista.length
        ? html`<${Estado} icone="users" titulo=${pessoas.length ? 'Ninguém com esse nome' : 'Ninguém disponível para conversa direta'}
            texto=${pessoas.length ? '' : 'A regra da sua Unidade define com quem você pode conversar.'} />`
        : null}
      ${lista.length
        ? html`<div class="c-chat-pessoas" role="list">
            ${lista.map((p) => html`<button key=${p.id} type="button" class="c-chat-item" role="listitem" disabled=${abrindo !== null || null}
                onClick=${() => abrir(p)} title=${`Conversar com ${p.nome}`}>
                <span class="c-avatar" aria-hidden="true">${p.iniciais}</span>
                <span class="c-chat-item-nome">${p.nome}</span>
                <span class="c-ajuda">${[p.cargo, p.unidade_nome].filter(Boolean).join(' · ')}</span>
              </button>`)}
          </div>`
        : null}
      ${erro ? html`<div class="c-faixa c-faixa--perigo" role="alert"><${Ic} nome="warning" /><div class="c-faixa-txt"><p>${erro}</p></div></div>` : null}
    </div>
  </${Janela}>`;
}

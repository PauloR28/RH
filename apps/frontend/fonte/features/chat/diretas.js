import { html, useEffect, useState } from '../../infraestrutura-react.js';
import { Esqueleto, Estado, Ic, Janela } from '../../ui/components/ds.js?v=20261229-chat-diretas';
import { AvatarChat } from './avatar.js?v=20261229-chat-diretas';
import { SelecaoQuem, vazio } from './quem.js?v=20261229-chat-diretas';
import { abrirDmChat, definirRegraDmChat, listarCanaisAdminChat, listarPessoasDmChat, listarUnidadesRegraDmChat } from '../../services/api/chat.js?v=20261229-chat-diretas';

// Nova conversa direta (Etapa 4): lista simples das pessoas com quem a regra da Unidade permite conversar
// (especificas, livre). Só peças já aprovadas: janela do DS e itens da faixa do chat (avatar, nome, cargo).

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
                <${AvatarChat} avatar=${p.avatar} iniciais=${p.iniciais} />
                <span class="c-chat-item-nome">${p.nome}</span>
                <span class="c-ajuda">${[p.cargo, p.unidade_nome].filter(Boolean).join(' · ')}</span>
              </button>`)}
          </div>`
        : null}
      ${erro ? html`<div class="c-faixa c-faixa--perigo" role="alert"><${Ic} nome="warning" /><div class="c-faixa-txt"><p>${erro}</p></div></div>` : null}
    </div>
  </${Janela}>`;
}

// Regra da conversa direta por Unidade (Quadro 4 da amostra v6, aprovado em 13/11/2026). Só para chat.administrar;
// o servidor confere a permissão e o escopo da Unidade, grava na auditoria e avisa as telas abertas (evento "canais").
export const REGRAS_DM = [
  ['especificas', 'Pessoas específicas', 'Operador fala com o supervisor dele. Supervisor, Gestor e Control Desk falam com a equipe e entre si. As pessoas e os cargos escolhidos (ex.: BKO) falam com qualquer pessoa da Unidade.'],
  ['livre', 'Livre', 'Qualquer pessoa da Unidade fala com qualquer outra.'],
  ['desligada', 'Desligada', 'Ninguém conversa direto. A seção "Mensagens diretas" some.'],
];

const daEscolha = (u) => ({ ...vazio(), pessoas: new Set(u?.dm_pessoas || []), perfis: new Set(u?.dm_perfis || []) });

export function RegraConversaDireta({ unidadeInicial = '', aoFechar, aoSalvar }) {
  const [unidades, setUnidades] = useState(null);
  const [unidade, setUnidade] = useState(unidadeInicial);
  const [regra, setRegra] = useState('especificas');
  const [escolha, setEscolha] = useState(vazio());
  const [dadosUnidade, setDadosUnidade] = useState(null);
  const [erro, setErro] = useState('');
  const [salvando, setSalvando] = useState(false);

  useEffect(() => {
    listarUnidadesRegraDmChat()
      .then((r) => {
        const ligadas = (r.unidades || []).filter((u) => u.chat_ligado);
        setUnidades(ligadas);
        const escolhida = ligadas.find((u) => u.chave === unidadeInicial) || ligadas[0];
        if (escolhida) {
          setUnidade(escolhida.chave);
          setRegra(escolhida.regra_dm || 'especificas');
          setEscolha(daEscolha(escolhida));
        }
      })
      .catch((e) => setErro(e?.message || 'Não foi possível carregar as Unidades.'));
  }, []);

  // Trocou a Unidade: mostra a regra dela.
  const trocarUnidade = (chave) => {
    setUnidade(chave);
    const u = (unidades || []).find((x) => x.chave === chave);
    setRegra(u?.regra_dm || 'especificas');
    setEscolha(daEscolha(u));
  };
  // Pessoas e cargos que podem ser escolhidos vêm da própria Unidade (mesma lista da configuração de canais).
  useEffect(() => {
    if (!unidade) return;
    setDadosUnidade(null);
    listarCanaisAdminChat(unidade).then(setDadosUnidade).catch((e) => setErro(e?.message || 'Não foi possível carregar as pessoas.'));
  }, [unidade]);
  const salvar = async (evento) => {
    evento?.preventDefault();
    if (!unidade) return;
    setSalvando(true);
    setErro('');
    try {
      aoSalvar?.(await definirRegraDmChat(unidade, regra, [...escolha.pessoas], [...escolha.perfis]));
    } catch (e) {
      setErro(e?.message || 'Não foi possível salvar a regra.');
      setSalvando(false);
    }
  };

  const rodape = html`
    <button type="button" class="c-botao c-botao--secundario" onClick=${aoFechar}>Cancelar</button>
    <button type="submit" form="c-chat-cfg-dm-form" class="c-botao c-botao--principal" disabled=${salvando || !unidade || null}>
      <${Ic} nome="check" />${salvando ? 'Salvando…' : 'Salvar'}</button>`;

  return html`<${Janela} titulo="Conversa direta" onClose=${aoFechar} rodape=${rodape}>
    <form id="c-chat-cfg-dm-form" class="c-janela-corpo c-chat-cfg c-chat-cfg-dm" noValidate onSubmit=${salvar}>
      ${unidades === null && !erro
        ? html`<${Esqueleto} linhas=${3} />`
        : html`
            <label class="c-campo">
              <span class="c-rotulo">Unidade</span>
              <select class="c-entrada" value=${unidade} onChange=${(e) => trocarUnidade(e.target.value)}>
                ${(unidades || []).map((u) => html`<option key=${u.chave} value=${u.chave}>${u.nome}</option>`)}
              </select>
            </label>
            <div class="c-campo" role="radiogroup" aria-labelledby="c-chat-cfg-dm-rotulo">
              <span class="c-rotulo" id="c-chat-cfg-dm-rotulo">Quem pode conversar direto</span>
              <div class="c-chat-cfg-dm-opcoes">
                ${REGRAS_DM.map(([valor, titulo, ajuda]) => html`<label key=${valor} class="c-marcar">
                  <input type="radio" name="chat-regra-dm" value=${valor} checked=${regra === valor} onChange=${() => setRegra(valor)} />
                  <span><b>${titulo}</b><span class="c-ajuda">${ajuda}</span></span>
                </label>`)}
              </div>
            </div>
            ${regra === 'especificas'
              ? (dadosUnidade
                ? html`<${SelecaoQuem} rotulo="Quem fala com qualquer pessoa da Unidade" escolha=${escolha} aoMudar=${setEscolha}
                    pessoas=${dadosUnidade.pessoas || []} perfis=${dadosUnidade.perfis || []} equipes=${[]} semEquipes />`
                : html`<${Esqueleto} linhas=${2} />`)
              : null}
            <div class="c-faixa c-faixa--informacao" role="note"><${Ic} nome="lock" /><div class="c-faixa-txt"><p>Só as 2 pessoas leem a conversa direta. Nem o Administrador vê.</p></div></div>`}
      ${erro ? html`<div class="c-faixa c-faixa--perigo" role="alert"><${Ic} nome="warning" /><div class="c-faixa-txt"><p>${erro}</p></div></div>` : null}
    </form>
  </${Janela}>`;
}

import { html, useEffect, useState } from '../../infraestrutura-react.js';
import { Esqueleto, Estado, Ic } from '../../ui/components/ds.js?v=20261214-abas-escalas';
import { definirIconeChat } from '../../services/api/chat.js?v=20261214-abas-escalas';
import { ICONES_CHAT, iconeChatValido } from './icones.js?v=20261214-abas-escalas';

// Tecnologia > Chat > Aparência (amostra 5f aprovada em 13/12/2026, opção B): o Administrador escolhe o ícone do Chat no topo
// para todas as pessoas de uma operação. O servidor guarda só o NOME do ícone (lista fixa) e avisa as telas abertas.
export function AbaAparencia({ unidades, erro, aoSalvar }) {
  const ligadas = (unidades || []).filter((u) => u.chat_ligado);
  const [unidade, setUnidade] = useState('');
  const [icone, setIcone] = useState('chat-circle');
  const [salvando, setSalvando] = useState(false);
  const [aviso, setAviso] = useState({ tipo: '', texto: '' });
  const atual = ligadas.find((u) => u.chave === unidade);
  const salvo = iconeChatValido(atual?.icone);

  useEffect(() => {
    if (!unidade && ligadas.length) setUnidade(ligadas[0].chave);
  }, [unidades]);
  useEffect(() => { setIcone(salvo); }, [unidade, salvo]);

  const salvar = async (novo) => {
    setSalvando(true);
    setAviso({ tipo: '', texto: '' });
    try {
      await definirIconeChat(unidade, novo);
      setAviso({ tipo: 'ok', texto: 'Ícone salvo. As telas abertas se atualizam sozinhas.' });
      aoSalvar?.();
    } catch (e) {
      setAviso({ tipo: 'erro', texto: e?.message || 'Não foi possível salvar o ícone.' });
    } finally {
      setSalvando(false);
    }
  };

  if (erro) return html`<div class="c-faixa c-faixa--perigo" role="alert"><${Ic} nome="warning" /><div class="c-faixa-txt"><p>${erro}</p></div></div>`;
  if (unidades === null) return html`<${Esqueleto} linhas=${3} />`;
  if (!ligadas.length) return html`<${Estado} icone="users" titulo="Nenhuma Unidade com o Chat ligado." texto="Quem administra liga a função Chat em Acessos." />`;
  return html`<section class="c-tabela-caixa c-chat-aparencia">
    <label class="c-campo">
      <span class="c-rotulo">Operação</span>
      <select class="c-entrada c-entrada--compacta" value=${unidade} onChange=${(e) => setUnidade(e.target.value)}>
        ${ligadas.map((u) => html`<option key=${u.chave} value=${u.chave}>${u.nome}</option>`)}
      </select>
    </label>
    <div class="c-campo" role="radiogroup" aria-labelledby="c-chat-icone-rotulo">
      <span class="c-rotulo" id="c-chat-icone-rotulo">Ícone do Chat no topo (todos da operação)</span>
      <span class="c-ajuda">Todo mundo da operação vê este ícone ao lado dos Avisos.</span>
      <div class="c-chat-icones">
        ${ICONES_CHAT.map(([nome, rotulo]) => html`<button key=${nome} type="button" role="radio" aria-checked=${icone === nome ? 'true' : 'false'}
            class=${`c-chat-icone-opcao${icone === nome ? ' c-chat-icone-opcao--on' : ''}`} onClick=${() => setIcone(nome)}>
            <${Ic} nome=${nome} /><span>${rotulo}</span></button>`)}
      </div>
    </div>
    ${aviso.texto ? html`<div class=${`c-faixa ${aviso.tipo === 'erro' ? 'c-faixa--perigo' : 'c-faixa--informacao'}`} role=${aviso.tipo === 'erro' ? 'alert' : 'status'}>
      <${Ic} nome=${aviso.tipo === 'erro' ? 'warning' : 'check-circle'} /><div class="c-faixa-txt"><p>${aviso.texto}</p></div></div>` : null}
    <div class="c-chat-icone-acoes">
      <button type="button" class="c-botao c-botao--principal" disabled=${salvando || icone === salvo || null} onClick=${() => salvar(icone)}>
        <${Ic} nome="check" />${salvando ? 'Salvando…' : 'Salvar'}</button>
      <button type="button" class="c-botao c-botao--secundario" disabled=${salvando || salvo === 'chat-circle' || null}
        onClick=${() => { setIcone('chat-circle'); salvar('chat-circle'); }}>Voltar ao padrão</button>
    </div>
  </section>`;
}

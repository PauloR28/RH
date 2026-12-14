import { html, useEffect, useState } from '../../infraestrutura-react.js';
import { AvatarChat } from './avatar.js?v=20261214-abas-escalas';
import { Ic } from '../../ui/components/ds.js?v=20261214-abas-escalas';
import { listarMarcaveisChat } from '../../services/api/chat.js?v=20261214-abas-escalas';

// Marcar pessoa com @ (Etapa 5c, amostra aprovada em 13/12/2026). O texto continua com "@NOME" escrito; quem foi marcado de
// verdade vai em `mencoes` (ids) e o servidor confere se a pessoa vê o canal.

const semAcento = (t) => String(t || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();

/** Palavra que está sendo digitada depois de um "@" logo antes do cursor: { ini, termo } ou null. */
export function arrobaNoCursor(texto, cursor) {
  const antes = String(texto || '').slice(0, cursor);
  const m = antes.match(/(^|\s)@([^\s@]{0,30})$/u);
  return m ? { ini: antes.length - m[2].length - 1, termo: m[2] } : null;
}

/** Quem combina com o que foi digitado depois do "@" (começa pelo nome, ou qualquer palavra do nome). */
export function filtrarMarcaveis(pessoas, termo) {
  const t = semAcento(termo);
  const lista = (pessoas || []).filter((p) => !t || semAcento(p.nome).split(/\s+/).some((w) => w.startsWith(t)) || semAcento(p.nome).startsWith(t));
  return lista.slice(0, 6);
}

/** Só segue para o servidor quem ainda está escrito no texto (apagou o "@NOME" = desmarcou). */
export function idsMarcados(texto, marcados) {
  const base = semAcento(texto);
  return [...marcados.entries()].filter(([, nome]) => base.includes(`@${semAcento(nome)}`)).map(([id]) => id);
}

const escapar = (t) => t.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');

/** Texto da mensagem com cada "@NOME" marcado em destaque (chip azul; azul cheio quando é a pessoa logada). */
export function comMarcacoes(texto, mencoes, euId) {
  if (!texto || !mencoes?.length) return texto;
  const nomes = [...mencoes].sort((a, b) => b.nome.length - a.nome.length);
  const regra = new RegExp(`@(${nomes.map((m) => escapar(m.nome)).join('|')})`, 'giu');
  const partes = [];
  let pos = 0;
  for (const achado of texto.matchAll(regra)) {
    const dono = nomes.find((m) => semAcento(m.nome) === semAcento(achado[1]));
    if (achado.index > pos) partes.push(texto.slice(pos, achado.index));
    partes.push(html`<span key=${`m${achado.index}`} class=${`c-chat-mencao${dono && dono.id === euId ? ' c-chat-mencao--eu' : ''}`}>${achado[0]}</span>`);
    pos = achado.index + achado[0].length;
  }
  if (!partes.length) return texto;
  if (pos < texto.length) partes.push(texto.slice(pos));
  return partes;
}

/** Quem pode ser marcado no canal (carrega uma vez por canal). */
export function useMarcaveis(idCanal, ativo) {
  const [pessoas, setPessoas] = useState([]);
  useEffect(() => {
    if (!ativo || !idCanal) { setPessoas([]); return undefined; }
    let vivo = true;
    listarMarcaveisChat(idCanal).then((r) => { if (vivo) setPessoas(r?.pessoas || []); }).catch(() => { if (vivo) setPessoas([]); });
    return () => { vivo = false; };
  }, [idCanal, ativo]);
  return pessoas;
}

/** Lista que abre sobre o campo ao digitar "@". As teclas (setas, Enter, Tab, Esc) são tratadas no campo de escrever. */
export function MenuMencao({ itens, ativo, aoEscolher }) {
  if (!itens.length) return null;
  return html`<div class="c-menu c-chat-mencao-menu" role="listbox" aria-label="Marcar pessoa">
    ${itens.map((p, i) => html`<button key=${p.id} type="button" role="option" aria-selected=${i === ativo ? 'true' : 'false'}
      class=${`c-menu-item${i === ativo ? ' c-chat-mencao-menu--ativo' : ''}`} onMouseDown=${(e) => { e.preventDefault(); aoEscolher(p); }}>
      <${AvatarChat} avatar=${p.avatar} iniciais=${String(p.nome).split(/\s+/).slice(0, 2).map((w) => w[0]).join('')} />
      <b>${p.nome}</b>${p.cargo ? html` <span class="c-ajuda">${p.cargo}</span>` : null}</button>`)}
    <div class="c-ajuda c-chat-mencao-dica"><${Ic} nome="at" /> ↑ ↓ escolhem · Enter marca · Esc fecha</div>
  </div>`;
}

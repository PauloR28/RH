import { html, useEffect, useRef, useState } from '../../infraestrutura-react.js';
import { Esqueleto, Estado, Ic, Janela } from '../../ui/components/ds.js?v=20261213-chat-encerrar';
import {
  editarMensagemModeracaoChat, excluirMensagemModeracaoChat, exportarConversasChat, fecharCanalChat, listarConversasChat, reabrirCanalChat,
} from '../../services/api/chat.js?v=20261213-chat-encerrar';

// Tecnologia > Chat > Conversas (amostra aprovada pelo Paulo em 13/12/2026). Filtrar, exportar (CSV/TXT), editar e excluir
// mensagens e fechar/reabrir canal. O servidor confere tudo: chat.exportar (exportar), chat.moderar (editar, excluir, fechar),
// escopo de operação e fora conversa direta (privada). Exportar e moderar ficam na Auditoria.

const quando = (iso) => (iso ? new Date(iso).toLocaleString('pt-BR', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' }) : '');
const VAZIO = { q: '', operacao: '', id_canal: '', de: '', ate: '', pagina: 1 };

function Erro({ texto }) {
  return html`<div class="c-faixa c-faixa--perigo" role="alert"><${Ic} nome="warning" /><div class="c-faixa-txt"><p>${texto}</p></div></div>`;
}

// Estado da aba num gancho para o botão "Exportar" poder ficar no cabeçalho da página.
export function useConversas({ podeExportar, podeModerar, ativo }) {
  const [filtro, setFiltro] = useState(VAZIO);
  const [dados, setDados] = useState(null);
  const [erro, setErro] = useState('');
  const [janela, setJanela] = useState(null); // { tipo: 'exportar' | 'editar' | 'excluir' | 'fechar', item?, canal? }
  const seq = useRef(0);
  const carregar = (f = filtro) => {
    const n = ++seq.current;
    listarConversasChat(f)
      .then((r) => { if (n === seq.current) { setDados(r); setErro(''); } })
      .catch((e) => { if (n === seq.current) { setErro(e?.message || 'Não foi possível carregar as conversas.'); setDados((d) => d || { itens: [], total: 0, operacoes: [], canais: [] }); } });
  };
  useEffect(() => {
    if (!ativo) return undefined;
    const t = setTimeout(() => carregar(), filtro.q ? 300 : 0);
    return () => clearTimeout(t);
  }, [ativo, filtro]);
  const mudar = (parte) => setFiltro((f) => ({ ...f, ...parte, pagina: parte.pagina || 1 }));
  return { filtro, mudar, dados, erro, janela, setJanela, carregar, podeExportar, podeModerar };
}

function Baixar({ c }) {
  const [formato, setFormato] = useState('csv');
  const [baixando, setBaixando] = useState(false);
  const [erro, setErro] = useState('');
  const f = c.filtro;
  const nomeOperacao = f.operacao ? (c.dados.operacoes.find((o) => o.chave === f.operacao)?.nome || f.operacao) : 'Todas as operações';
  const periodo = f.de || f.ate ? `${f.de || 'início'} a ${f.ate || 'hoje'}` : 'todo o período';
  const baixar = async () => {
    setBaixando(true);
    setErro('');
    try {
      const { blob, filename } = await exportarConversasChat(f, formato);
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = filename || `chat-conversas.${formato}`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(url), 60000);
      c.setJanela(null);
    } catch (e) {
      setErro(e?.message || 'Não foi possível exportar.');
      setBaixando(false);
    }
  };
  const rodape = html`<button type="button" class="c-botao c-botao--secundario" onClick=${() => c.setJanela(null)}>Cancelar</button>
    <button type="button" class="c-botao c-botao--principal" disabled=${baixando || !c.dados.total || null} onClick=${baixar}><${Ic} nome="download" />${baixando ? 'Baixando…' : 'Baixar'}</button>`;
  return html`<${Janela} titulo="Exportar conversas" onClose=${() => c.setJanela(null)} rodape=${rodape}>
    <div class="c-janela-corpo">
      <div class="c-campo"><span class="c-rotulo">Formato</span>
        <div class="c-chat-cfg-opcoes" role="radiogroup">
          <label class="c-marcar"><input type="radio" name="fmt" checked=${formato === 'csv'} onChange=${() => setFormato('csv')} />CSV (abre no Excel)</label>
          <label class="c-marcar"><input type="radio" name="fmt" checked=${formato === 'txt'} onChange=${() => setFormato('txt')} />TXT (texto simples)</label>
        </div></div>
      <div class="c-faixa c-faixa--informacao" role="status"><${Ic} nome="info" /><div class="c-faixa-txt"><p>Vai baixar <b>${c.dados.total} ${c.dados.total === 1 ? 'mensagem' : 'mensagens'}</b> · ${nomeOperacao} · ${periodo}. Colunas: pessoa, mensagem, data de envio, quem curtiu, canal e operação.</p></div></div>
      <div class="c-faixa c-faixa--atencao" role="status"><${Ic} nome="warning" /><div class="c-faixa-txt"><p>Conversas têm dados pessoais (LGPD). Esta exportação fica registrada na Auditoria com seu nome, data e filtro.</p></div></div>
      ${erro ? html`<${Erro} texto=${erro} />` : null}
    </div>
  </${Janela}>`;
}

function Editar({ c, item }) {
  const [texto, setTexto] = useState(item.texto);
  const [salvando, setSalvando] = useState(false);
  const [erro, setErro] = useState('');
  const salvar = async (e) => {
    e?.preventDefault();
    if (!texto.trim()) { setErro('A mensagem não pode ficar vazia.'); return; }
    setSalvando(true);
    setErro('');
    try { await editarMensagemModeracaoChat(item.id, texto); c.setJanela(null); c.carregar(); } catch (x) { setErro(x?.message || 'Não foi possível salvar.'); setSalvando(false); }
  };
  const rodape = html`<button type="button" class="c-botao c-botao--secundario" onClick=${() => c.setJanela(null)}>Cancelar</button>
    <button type="submit" form="c-chat-conv-edit" class="c-botao c-botao--principal" disabled=${salvando || null}><${Ic} nome="check" />${salvando ? 'Salvando…' : 'Salvar'}</button>`;
  return html`<${Janela} titulo="Editar mensagem" onClose=${() => c.setJanela(null)} rodape=${rodape}>
    <form id="c-chat-conv-edit" class="c-janela-corpo" noValidate onSubmit=${salvar}>
      <label class="c-campo"><span class="c-rotulo">Mensagem de ${item.autor} · ${quando(item.criado_em)}</span>
        <textarea class="c-entrada" rows="4" maxLength="4000" value=${texto} onInput=${(e) => setTexto(e.target.value)} />
        <span class="c-ajuda">Fica marcada como "(Editada)" e o texto anterior vai para a Auditoria.</span></label>
      ${erro ? html`<${Erro} texto=${erro} />` : null}
    </form>
  </${Janela}>`;
}

function Confirmar({ c, titulo, texto, rotulo, icone, aoConfirmar }) {
  const [ocupado, setOcupado] = useState(false);
  const [erro, setErro] = useState('');
  const ir = async () => {
    setOcupado(true);
    setErro('');
    try { await aoConfirmar(); c.setJanela(null); c.carregar(); } catch (x) { setErro(x?.message || 'Não foi possível concluir.'); setOcupado(false); }
  };
  const rodape = html`<button type="button" class="c-botao c-botao--secundario" onClick=${() => c.setJanela(null)}>Voltar</button>
    <button type="button" class="c-botao c-botao--principal" disabled=${ocupado || null} onClick=${ir}><${Ic} nome=${icone} />${rotulo}</button>`;
  return html`<${Janela} titulo=${titulo} tamanho="pequena" onClose=${() => c.setJanela(null)} rodape=${rodape}>
    <div class="c-janela-corpo"><p>${texto}</p>${erro ? html`<${Erro} texto=${erro} />` : null}</div>
  </${Janela}>`;
}

export function AbaConversas({ c }) {
  const { filtro, dados, erro, mudar } = c;
  if (!dados) return erro ? html`<${Erro} texto=${erro} />` : html`<${Esqueleto} linhas=${4} />`;
  const canais = dados.canais.filter((x) => !filtro.operacao || x.unidade === filtro.operacao);
  const canal = canais.find((x) => String(x.id) === String(filtro.id_canal));
  const paginas = Math.max(Math.ceil(dados.total / dados.tamanho), 1);
  return html`<div class="c-chat-admin-aba">
    <div class="c-filtros">
      <label class="c-com-icone c-busca"><${Ic} nome="magnifying-glass" />
        <input class="c-entrada c-entrada--compacta" type="search" placeholder="Buscar mensagem ou pessoa" aria-label="Buscar mensagem ou pessoa" value=${filtro.q}
          onInput=${(e) => mudar({ q: e.target.value })} /></label>
      <select class="c-entrada c-entrada--compacta" aria-label="Operação" value=${filtro.operacao} onChange=${(e) => mudar({ operacao: e.target.value, id_canal: '' })}>
        <option value="">Todas as operações</option>
        ${dados.operacoes.map((o) => html`<option key=${o.chave} value=${o.chave}>${o.nome}</option>`)}
      </select>
      <select class="c-entrada c-entrada--compacta" aria-label="Canal" value=${filtro.id_canal} onChange=${(e) => mudar({ id_canal: e.target.value })}>
        <option value="">Todos os canais</option>
        ${canais.map((x) => html`<option key=${x.id} value=${x.id}>${x.nome}${filtro.operacao ? '' : ` · ${x.unidade}`}${x.fechado ? ' (encerrado)' : ''}</option>`)}
      </select>
      <input class="c-entrada c-entrada--compacta" type="date" aria-label="De" value=${filtro.de} onInput=${(e) => mudar({ de: e.target.value })} />
      <input class="c-entrada c-entrada--compacta" type="date" aria-label="Até" value=${filtro.ate} onInput=${(e) => mudar({ ate: e.target.value })} />
      ${c.podeModerar && canal && !canal.fechado
        ? html`<button type="button" class="c-botao c-botao--secundario c-botao--compacto" onClick=${() => c.setJanela({ tipo: 'fechar', canal })}><${Ic} nome="lock" />Encerrar canal</button>`
        : null}
    </div>
    ${canal?.fechado
      ? html`<div class="c-faixa c-faixa--atencao" role="status"><${Ic} nome="lock" /><div class="c-faixa-txt"><p>Canal "${canal.nome}" encerrado. Ninguém envia mensagens; todos ainda leem.</p></div>
          ${c.podeModerar ? html`<button type="button" class="c-botao c-botao--texto c-botao--compacto" onClick=${() => c.setJanela({ tipo: 'reabrir', canal })}><${Ic} nome="lock-open" />Reabrir</button>` : null}</div>`
      : null}
    ${erro ? html`<${Erro} texto=${erro} />` : null}
    <div class="c-tabela-caixa">
      ${!dados.itens.length
        ? html`<${Estado} icone="chat-circle" titulo="Nenhuma mensagem com esse filtro." />`
        : html`<table class="c-tabela c-tabela--compacta">
            <thead><tr><th>Enviada</th><th>Pessoa</th><th>Mensagem</th><th>Canal</th><th>Operação</th><th class="c-centro">Curtidas</th>${c.podeModerar ? html`<th class="c-acoes"></th>` : null}</tr></thead>
            <tbody>${dados.itens.map((m) => html`<tr key=${m.id}>
              <td>${quando(m.criado_em)}</td><td data-papel="titulo"><b>${m.autor}</b></td>
              <td>${m.texto}${m.editada ? html` <span class="c-chat-editado">(Editada)</span>` : null}</td>
              <td>${m.canal}</td><td>${m.operacao}</td><td class="c-centro">${m.curtidas}</td>
              ${c.podeModerar
                ? html`<td class="c-acoes" data-papel="acoes">
                    <button type="button" class="c-botao c-botao--texto c-botao--icone c-botao--compacto" title="Editar" aria-label=${`Editar a mensagem de ${m.autor}`}
                      onClick=${() => c.setJanela({ tipo: 'editar', item: m })}><${Ic} nome="pencil-simple" /></button>
                    <button type="button" class="c-botao c-botao--texto c-botao--icone c-botao--compacto" title="Excluir" aria-label=${`Excluir a mensagem de ${m.autor}`}
                      onClick=${() => c.setJanela({ tipo: 'excluir', item: m })}><${Ic} nome="trash" /></button></td>`
                : null}
            </tr>`)}</tbody>
          </table>`}
    </div>
    <p class="c-ajuda">${dados.total} ${dados.total === 1 ? 'mensagem' : 'mensagens'} neste filtro.${c.podeExportar ? ' A exportação baixa só o que o filtro mostra.' : ''} Conversas diretas não aparecem aqui.
      ${paginas > 1
        ? html` Página ${dados.pagina} de ${paginas}
            <button type="button" class="c-botao c-botao--texto c-botao--compacto" disabled=${dados.pagina <= 1 || null} onClick=${() => mudar({ pagina: dados.pagina - 1 })}>Anterior</button>
            <button type="button" class="c-botao c-botao--texto c-botao--compacto" disabled=${dados.pagina >= paginas || null} onClick=${() => mudar({ pagina: dados.pagina + 1 })}>Próxima</button>`
        : null}</p>
  </div>`;
}

export function JanelasConversas({ c }) {
  const j = c.janela;
  if (!j || !c.dados) return null;
  if (j.tipo === 'exportar') return html`<${Baixar} c=${c} />`;
  if (j.tipo === 'editar') return html`<${Editar} c=${c} item=${j.item} />`;
  if (j.tipo === 'excluir') {
    return html`<${Confirmar} c=${c} titulo="Excluir mensagem?" icone="trash" rotulo="Excluir" aoConfirmar=${() => excluirMensagemModeracaoChat(j.item.id)}
      texto=${`A mensagem de ${j.item.autor} (${quando(j.item.criado_em)}) some do chat para todos, com curtidas e anexos. O texto fica guardado no banco.`} />`;
  }
  const fechar = j.tipo === 'fechar';
  return html`<${Confirmar} c=${c} titulo=${fechar ? 'Encerrar canal?' : 'Reabrir canal?'} icone=${fechar ? 'lock' : 'lock-open'} rotulo=${fechar ? 'Encerrar canal' : 'Reabrir canal'}
    aoConfirmar=${() => (fechar ? fecharCanalChat(j.canal.id) : reabrirCanalChat(j.canal.id))}
    texto=${fechar
      ? `O canal ${j.canal.nome} vai parar de receber mensagens. Todos continuam lendo o histórico, e você pode reabrir quando quiser. Fica registrado na Auditoria.`
      : `No canal ${j.canal.nome} todos que podiam enviar voltam a poder enviar.`} />`;
}

// Encerrar / reabrir direto na lista de Canais (mesmas rotas da aba Conversas).
export function JanelaEncerrarCanal({ canal, aoFechar, aoConcluir }) {
  const [ocupado, setOcupado] = useState(false);
  const [erro, setErro] = useState('');
  const abrir = Boolean(canal.fechado);
  const ir = async () => {
    setOcupado(true);
    setErro('');
    try { await (abrir ? reabrirCanalChat(canal.id) : fecharCanalChat(canal.id)); aoConcluir(); } catch (x) { setErro(x?.message || 'Não foi possível concluir.'); setOcupado(false); }
  };
  const rodape = html`<button type="button" class="c-botao c-botao--secundario" onClick=${aoFechar}>Voltar</button>
    <button type="button" class="c-botao c-botao--principal" disabled=${ocupado || null} onClick=${ir}><${Ic} nome=${abrir ? 'lock-open' : 'lock'} />${abrir ? 'Reabrir canal' : 'Encerrar canal'}</button>`;
  return html`<${Janela} titulo=${abrir ? 'Reabrir canal?' : 'Encerrar canal?'} tamanho="pequena" onClose=${aoFechar} rodape=${rodape}>
    <div class="c-janela-corpo">
      <p>${abrir
    ? html`No canal <b>${canal.nome}</b> todos que podiam enviar voltam a poder enviar.`
    : html`O canal <b>${canal.nome}</b> (${canal.unidade_nome}) vai <b>parar de receber mensagens</b>. Todos continuam lendo o histórico, e você pode reabrir quando quiser.`}</p>
      ${abrir ? null : html`<p class="c-ajuda">Fica registrado na Auditoria quem encerrou e quando.</p>`}
      ${erro ? html`<${Erro} texto=${erro} />` : null}
    </div>
  </${Janela}>`;
}

// Tela de "Relatórios e Históricos > Chat > Conversas do Chat": só ver e exportar (editar/excluir ficam em Tecnologia).
export function ConversasNoRelatorio() {
  const c = useConversas({ podeExportar: true, podeModerar: false, ativo: true });
  return html`<div class="c-chat-admin">
    <div class="c-cab-dir" style=${{ display: "flex", justifyContent: "flex-end", marginBottom: "8px" }}>
      <button type="button" class="c-botao c-botao--principal c-botao--compacto" onClick=${() => c.setJanela({ tipo: 'exportar' })}><${Ic} nome="download" />Exportar</button></div>
    <${AbaConversas} c=${c} /><${JanelasConversas} c=${c} /></div>`;
}

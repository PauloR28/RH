import { html, useEffect, useState } from '../../infraestrutura-react.js';
import { Esqueleto, Estado, Ic, Janela, Selo } from '../../ui/components/ds.js?v=20261208-treinamento-provas';
import { exportarLeituraChat, relatorioLeituraChat } from '../../services/api/chat.js?v=20261208-treinamento-provas';
import { aoEventoChat } from '../../shared/chat-tempo-real.js?v=20261208-treinamento-provas';

// "Quem leu" (Quadro 5 da amostra v7, aprovado em 13/11/2026): relatório de leitura de um comunicado. Só aparece para o
// autor e para quem tem chat.administrar; o servidor confere de novo. Abre na aba "Não leram".

const dataHora = (iso) => (iso ? new Date(iso).toLocaleString('pt-BR', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' }) : '');
const iniciais = (nome) => {
  const partes = String(nome || '').split(' ').filter(Boolean);
  if (!partes.length) return '?';
  return (partes.length === 1 ? partes[0].slice(0, 2) : partes[0][0] + partes[partes.length - 1][0]).toUpperCase();
};
const trecho = (texto) => {
  const t = String(texto || '').replace(/\s+/g, ' ').trim();
  return t.length > 80 ? `${t.slice(0, 79).trimEnd()}…` : t;
};

function Linhas({ pessoas, leram }) {
  return html`<div class="c-tabela-caixa c-chat-leitura-tabela">
    <table class="c-tabela c-tabela--compacta">
      <thead><tr><th>Pessoa</th><th>Cargo</th><th>${leram ? 'Leu em' : 'Situação'}</th></tr></thead>
      <tbody>
        ${pessoas.map((p, i) => html`<tr key=${`${p.nome}-${i}`}>
          <td data-papel="titulo"><span class="c-chat-leitura-pessoa"><span class="c-avatar" aria-hidden="true">${iniciais(p.nome)}</span>${p.nome}</span></td>
          <td data-papel="info" data-prioridade="1" data-primeira="">${p.cargo || '—'}</td>
          ${leram
            ? html`<td data-papel="info" data-prioridade="1">${dataHora(p.leu_em)}</td>`
            : html`<td data-papel="selo"><${Selo} tom="atencao">Não leu</${Selo}></td>`}
        </tr>`)}
      </tbody>
    </table>
  </div>`;
}

export function QuemLeu({ mensagem, canal, aoFechar }) {
  const [rel, setRel] = useState(null);
  const [aba, setAba] = useState('nao');
  const [erro, setErro] = useState('');
  const [baixando, setBaixando] = useState(false);

  const carregar = () => relatorioLeituraChat(mensagem.id).then(setRel).catch((e) => setErro(e?.message || 'Não foi possível carregar quem leu.'));
  useEffect(() => {
    carregar();
    // Alguém curtiu/descurtiu este comunicado com a janela aberta: recarrega a contagem.
    return aoEventoChat((evento) => { if (evento.tipo === 'curtida' && evento.id_mensagem === mensagem.id) carregar(); });
  }, [mensagem.id]);

  const baixar = async () => {
    setBaixando(true);
    setErro('');
    try {
      const { blob, filename } = await exportarLeituraChat(mensagem.id);
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = filename || `chat-leitura-mensagem-${mensagem.id}.csv`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(url), 60000);
    } catch (e) {
      setErro(e?.message || 'Não foi possível baixar a planilha.');
    } finally {
      setBaixando(false);
    }
  };

  const leram = rel?.leram || [];
  const naoLeram = rel?.nao_leram || [];
  const total = leram.length + naoLeram.length;
  const pct = total ? Math.round((leram.length / total) * 100) : 0;
  const rodape = html`
    <span class="c-esq"><button type="button" class="c-botao c-botao--secundario" disabled=${!rel || baixando || null} onClick=${baixar}>
      <${Ic} nome="tray-arrow-down" />${baixando ? 'Baixando…' : 'Baixar planilha'}</button></span>
    <button type="button" class="c-botao c-botao--principal" onClick=${aoFechar}>Fechar</button>`;

  return html`<${Janela} titulo="Quem leu" onClose=${aoFechar} rodape=${rodape}>
    <div class="c-janela-corpo c-chat-leitura">
      <p class="c-ajuda">Comunicado de ${dataHora(mensagem.criado_em)} em ${canal.nome}: "${trecho(mensagem.texto) || (mensagem.anexo ? mensagem.anexo.nome : '')}"</p>
      ${!rel && !erro ? html`<${Esqueleto} linhas=${4} />` : null}
      ${rel
        ? html`
            <div class="c-faixa c-faixa--informacao" role="status"><${Ic} nome="thumbs-up" /><div class="c-faixa-txt"><p>
              <b>${leram.length} de ${total} leram (${pct}%).</b> ${naoLeram.length === 1 ? '1 ainda não leu.' : `${naoLeram.length} ainda não leram.`}</p></div></div>
            <div class="c-abas" role="tablist" aria-label="Leitura">
              <button type="button" class="c-aba" role="tab" aria-selected=${aba === 'leram' ? 'true' : 'false'} onClick=${() => setAba('leram')}>
                Leram <span class="c-conta">${leram.length}</span></button>
              <button type="button" class="c-aba" role="tab" aria-selected=${aba === 'nao' ? 'true' : 'false'} onClick=${() => setAba('nao')}>
                Não leram <span class="c-conta">${naoLeram.length}</span></button>
            </div>
            <div class="c-chat-leitura-lista" role="tabpanel">
              ${aba === 'leram'
                ? leram.length ? html`<${Linhas} pessoas=${leram} leram=${true} />` : html`<${Estado} icone="eye" titulo="Ninguém leu ainda" />`
                : naoLeram.length ? html`<${Linhas} pessoas=${naoLeram} leram=${false} />` : html`<${Estado} icone="check" titulo="Todos leram" />`}
            </div>`
        : null}
      ${erro ? html`<div class="c-faixa c-faixa--perigo" role="alert"><${Ic} nome="warning" /><div class="c-faixa-txt"><p>${erro}</p></div></div>` : null}
    </div>
  </${Janela}>`;
}

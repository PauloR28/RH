import { html, useCallback, useEffect, useMemo, useRef, useState } from '../../../infraestrutura-react.js?v=20261208-treinamento-provas';
import { EmptyState, LoadingState, ModalPadrao } from '../../../ui/componentes-compartilhados.js?v=20261208-treinamento-provas';
import { IconeSvg } from '../../../ui/icone.js?v=20261208-treinamento-provas';
import { AbasConsole, idAba, idPainel } from '../../../ui/components/console-primitivas.js?v=20261208-treinamento-provas';
import { ContextField, PainelFlutuante } from '../../../ui/components/modulo-primitivas.js?v=20261208-treinamento-provas';
import { Icone } from './escala-ui.js?v=20261208-treinamento-provas';
import { horasDec } from './comum.js?v=20261208-treinamento-provas';
import { exportarRelatorioWfm, lerRelatorioWfm } from '../../../services/api/wfm.js?v=20261208-treinamento-provas';
import { baixarArquivo } from '../../../features/monitoria/comum.js?v=20261208-treinamento-provas';
import { CabPagina, Esqueleto, Estado, Faixa, Ic, Janela, MenuAcoes } from '../../../ui/components/ds.js?v=20261208-treinamento-provas';
import { CartaoGrafico, GraficoBarrasH, GraficoBarrasSobrepostas, GraficoColunas, GraficoEmpilhada, GraficoRosca, GraficoSerieDiaria, GraficoSituacao, LegendaSerieDiaria, LegendaSimples, fmt } from './graficos.js?v=20261208-treinamento-provas';

// Relatórios do WFM (Supervisor, Control Desk, Gestor, Analista de TI). Seis visões sobre um período de UMA escala:
// Painel (indicadores com comparação ao período anterior + gráficos), Resumo por operador, Escalas, Presenças, Trocas e Aprovações.
// O servidor aplica o escopo (Supervisor = equipe) e calcula tudo com a última versão publicada de cada mês; a tela só
// filtra, ordena, pagina, mostra e exporta. "Como é calculado" fica sempre à mão para justificar cada número.

const VISOES = [
  { id: 'painel', rotulo: 'Painel', icone: 'monitoring', dica: 'Indicadores, comparações e gráficos do período' },
  { id: 'resumo', rotulo: 'Resumo', icone: 'table_chart', dica: 'Horas, presença e faltas por operador (clique numa linha para ver o detalhe)', totais: true },
  { id: 'escalas', rotulo: 'Escalas', icone: 'history', dica: 'Versões publicadas e quem aprovou' },
  { id: 'presencas', rotulo: 'Presenças', icone: 'fact_check', dica: 'Presença e falta dia a dia', totais: true },
  { id: 'trocas', rotulo: 'Trocas', icone: 'compare_arrows', dica: 'Pedidos, aprovações e reprovações' },
  { id: 'aprovacoes', rotulo: 'Aprovações', icone: 'verified', dica: 'Envio, aprovação, declínio e publicação' },
];
const NUMERICAS = ['numero', 'horas', 'percentual', 'variacao', 'media']; // 'media' (ex.: nota média) não soma no total
const TAMANHOS = [25, 50, 100];
const CORES_PRESENCA = ['var(--wfm-g-ok)', 'var(--wfm-g-perigo)', 'var(--wfm-g-aviso)', 'var(--wfm-g-marca-clara)', 'var(--wfm-g-neutro)'];
const CORES_TROCA = ['var(--wfm-g-ok)', 'var(--wfm-g-marca)', 'var(--wfm-g-aviso)', 'var(--wfm-g-perigo)', 'var(--wfm-g-marca-clara)', 'var(--wfm-g-neutro)'];

const pad = (n) => String(n).padStart(2, '0');
const iso = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
// Períodos que incluem o dia de hoje terminam HOJE (dias futuros só entram se o usuário escolher a data em "Personalizado").
const PERIODOS = {
  mes: { rotulo: 'Mês atual', calc: () => { const h = new Date(); return [iso(new Date(h.getFullYear(), h.getMonth(), 1)), iso(h)]; } },
  anterior: { rotulo: 'Mês anterior', calc: () => { const h = new Date(); return [iso(new Date(h.getFullYear(), h.getMonth() - 1, 1)), iso(new Date(h.getFullYear(), h.getMonth(), 0))]; } },
  trinta: { rotulo: 'Últimos 30 dias', calc: () => { const h = new Date(); const i = new Date(h); i.setDate(i.getDate() - 29); return [iso(i), iso(h)]; } },
  ano: { rotulo: 'Ano atual', calc: () => { const h = new Date(); return [`${h.getFullYear()}-01-01`, iso(h)]; } },
};
const br = (isoData) => (isoData ? isoData.split('-').reverse().join('/') : '');

// Horas decimais (ex.: 7,5) -> "hh:mm:ss" (07:30:00).
const fmtHoras = (v) => {
  const total = Math.round((Number(v) || 0) * 3600);
  return `${pad(Math.floor(total / 3600))}:${pad(Math.floor((total % 3600) / 60))}:${pad(total % 60)}`;
};

const fmtValor = (v, tipo) => {
  if (v === null || v === undefined || v === '') return '—';
  if (tipo === 'percentual') return `${fmt(v, 1)}%`;
  if (tipo === 'horas') return fmtHoras(v);
  if (tipo === 'variacao') return `${Number(v) > 0 ? '+' : ''}${fmt(v, 2)}`;
  return fmt(v);
};

// Selo do estado a partir do texto (o servidor devolve o rótulo já em português).
function tomEstado(texto) {
  const t = String(texto || '').toLowerCase();
  if (t.includes('justificada') || t.includes('aguardando') || t.includes('sem lançamento') || t.includes('enviada') || t.includes('andamento')) return 'mon-badge--pendente';
  if (/^(falta|reprovada|declinada|recusada|bloqueada|invalidada)/.test(t) || t.includes('violação')) return 'mon-badge--critico';
  if (/^(presente|aprovada|publicada|vigente)/.test(t)) return 'mon-badge--ok';
  return 'mon-badge--nula';
}

function Celula({ coluna, valor }) {
  if (coluna.tipo === 'estado') return html`<span class=${`mon-badge ${tomEstado(valor)}`}>${valor || '—'}</span>`;
  if (coluna.tipo === 'variacao') {
    const tom = valor > 0 ? 'is-sobe' : valor < 0 ? 'is-desce' : '';
    return html`<span class=${`wfm-rel-num wfm-rel-var ${tom}`}>${fmtValor(valor, 'variacao')}</span>`;
  }
  if (NUMERICAS.includes(coluna.tipo)) return html`<span class="wfm-rel-num">${fmtValor(valor, coluna.tipo)}</span>`;
  return valor === '' || valor === null || valor === undefined ? html`<span class="mon-muted">—</span>` : html`${valor}`;
}

// ---------------------------------------------------------------------------------------------------- tabela
function comparar(a, b, tipo) {
  const va = a ?? null, vb = b ?? null;
  if (va === null && vb === null) return 0;
  if (va === null) return 1; // vazio sempre no fim
  if (vb === null) return -1;
  if (NUMERICAS.includes(tipo)) return Number(va) - Number(vb);
  return String(va).localeCompare(String(vb), 'pt-BR', { numeric: true, sensitivity: 'base' });
}

function TabelaDados({ colunas, linhas, comTotais, onLinha }) {
  const [ordem, setOrdem] = useState(null); // { chave, dir }
  const [pagina, setPagina] = useState(0);
  const [tamanho, setTamanho] = useState(TAMANHOS[0]);
  useEffect(() => { setPagina(0); }, [linhas, tamanho]);

  const ordenadas = useMemo(() => {
    if (!ordem) return linhas;
    const col = colunas.find((c) => c.chave === ordem.chave);
    const dir = ordem.dir === 'desc' ? -1 : 1;
    return [...linhas].sort((x, y) => {
      const nulos = (x[ordem.chave] ?? null) === null || (y[ordem.chave] ?? null) === null;
      return nulos ? comparar(x[ordem.chave], y[ordem.chave], col.tipo) : dir * comparar(x[ordem.chave], y[ordem.chave], col.tipo);
    });
  }, [linhas, ordem, colunas]);
  const paginas = Math.max(1, Math.ceil(ordenadas.length / tamanho));
  const atual = Math.min(pagina, paginas - 1);
  const fatia = ordenadas.slice(atual * tamanho, atual * tamanho + tamanho);
  const totais = useMemo(() => {
    if (!comTotais) return null;
    return Object.fromEntries(colunas.filter((c) => ['numero', 'horas'].includes(c.tipo)).map((c) => [c.chave, linhas.reduce((t, l) => t + (Number(l[c.chave]) || 0), 0)]));
  }, [comTotais, colunas, linhas]);

  const alternar = (chave) => setOrdem((o) => (o?.chave !== chave ? { chave, dir: 'asc' } : o.dir === 'asc' ? { chave, dir: 'desc' } : null));
  const abrir = (l) => onLinha && onLinha(l);

  return html`
    <div class="wfm-rel-tabela-bloco">
      <div class="mon-tabela-wrap wfm-rel-tabela">
        <table class="mon-tabela wfm-rel-t">
          <thead><tr>${colunas.map((c) => {
            const ativo = ordem?.chave === c.chave;
            return html`<th key=${c.chave} class=${NUMERICAS.includes(c.tipo) ? 'wfm-rel-num' : ''} aria-sort=${ativo ? (ordem.dir === 'asc' ? 'ascending' : 'descending') : 'none'}>
              <button type="button" class=${`wfm-rel-ordenar ${ativo ? 'is-ativo' : ''}`} onClick=${() => alternar(c.chave)} title="Ordenar">${c.rotulo}<span aria-hidden="true">${ativo ? (ordem.dir === 'asc' ? '↑' : '↓') : '↕'}</span></button></th>`;
          })}</tr></thead>
          <tbody>${fatia.map((l, i) => html`<tr key=${i} class=${onLinha ? 'is-clicavel' : ''} tabIndex=${onLinha ? 0 : undefined} onClick=${() => abrir(l)} onKeyDown=${(e) => { if (onLinha && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); abrir(l); } }}>
            ${colunas.map((c) => html`<td key=${c.chave}><${Celula} coluna=${c} valor=${l[c.chave]} /></td>`)}</tr>`)}</tbody>
          ${totais ? html`<tfoot><tr>${colunas.map((c, i) => html`<td key=${c.chave} class=${NUMERICAS.includes(c.tipo) ? 'wfm-rel-num' : ''}>${i === 0 ? `Total (${linhas.length})` : c.chave in totais ? fmtValor(totais[c.chave], c.tipo) : ''}</td>`)}</tr></tfoot>` : null}
        </table>
      </div>
      <div class="wfm-rel-paginacao">
        <label>Linhas por página
          <select class="form-select" value=${tamanho} onChange=${(e) => setTamanho(Number(e.target.value))}>${TAMANHOS.map((t) => html`<option key=${t} value=${t}>${t}</option>`)}</select></label>
        <span class="mon-muted">${ordenadas.length ? `${atual * tamanho + 1}–${Math.min(ordenadas.length, atual * tamanho + tamanho)} de ${fmt(ordenadas.length)}` : '0 linhas'}</span>
        <span class="wfm-rel-paginacao-botoes">
          <button type="button" class="btn btn-outline-secondary btn-sm" disabled=${atual === 0} onClick=${() => setPagina(atual - 1)} aria-label="Página anterior"><span class="material-symbols-outlined" aria-hidden="true">${IconeSvg('chevron_left')}</span></button>
          <span class="mon-muted">${atual + 1} / ${paginas}</span>
          <button type="button" class="btn btn-outline-secondary btn-sm" disabled=${atual >= paginas - 1} onClick=${() => setPagina(atual + 1)} aria-label="Próxima página"><span class="material-symbols-outlined" aria-hidden="true">${IconeSvg('chevron_right')}</span></button>
        </span>
      </div>
    </div>`;
}

// ---------------------------------------------------------------------------------------------------- painel
function Indicador({ k }) {
  const sobe = k.variacao > 0, desce = k.variacao < 0;
  let tom = 'is-neutro';
  if (k.variacao !== null && k.melhor !== 'neutra') tom = (sobe && k.melhor === 'alta') || (desce && k.melhor === 'baixa') ? 'is-bom' : (sobe || desce) ? 'is-ruim' : 'is-neutro';
  const valor = k.valor === null || k.valor === undefined ? '—' : k.unidade === 'h' ? fmtHoras(k.valor) : fmt(k.valor, k.unidade === '%' ? 1 : 0);
  return html`<div class="wfm-rel-kpi" title=${k.dica}>
    <span>${k.rotulo}</span>
    <strong>${valor}${k.valor !== null && k.unidade ? html`<small>${k.unidade === 'h' ? '' : k.unidade}</small>` : null}</strong>
    ${k.chave === 'horas_trabalhadas' ? null : html`<em class=${`wfm-rel-delta ${tom}`}>${k.variacao === null ? 'sem base de comparação' : html`<span aria-hidden="true">${sobe ? '▲' : desce ? '▼' : '='}</span> ${k.variacao > 0 ? '+' : ''}${fmt(k.variacao, 1)}% vs. anterior`}</em>
    <small class="wfm-rel-anterior">${k.anterior === null || k.anterior === undefined ? '' : `Anterior: ${k.unidade === 'h' ? fmtHoras(k.anterior) : `${fmt(k.anterior, k.unidade === '%' ? 1 : 0)}${k.unidade}`}`}</small>`}
  </div>`;
}

function Painel({ painel, resumido = false }) {
  const g = painel.graficos;
  const semDados = !painel.totais.dias_escalados && !painel.totais.trocas;
  return html`
    <div class="wfm-p">
      ${semDados ? html`<div class="mon-alerta mon-alerta--info" role="status">Não há dias de trabalho de escala publicada neste período. Os indicadores ficam zerados até uma escala ser publicada.</div>` : null}

      <section class="wfm-p-sessao" aria-label="Indicadores do período">
        <div class="wfm-rel-kpis wfm-p-kpis">${painel.kpis.map((k) => html`<${Indicador} key=${k.chave} k=${k} />`)}</div>
        <p class="wfm-p-apoio">Comparado com ${br(painel.anterior.ini)} a ${br(painel.anterior.fim)} (período imediatamente anterior, mesma duração).</p>
      </section>

      <section class="wfm-p-sessao" aria-label="Presença no período">
        <div class="wfm-p-grade wfm-p-grade--2">
          <${CartaoGrafico} titulo="Escalados × presentes por dia" subtitulo="Barras: escalados · linha: presentes · vermelho: faltas">
            <${GraficoSerieDiaria} serie=${g.serie_diaria} /></${CartaoGrafico}>
          <${CartaoGrafico} titulo="Absenteísmo por dia da semana" subtitulo="Faltas ÷ dias apurados">
            <${GraficoColunas} dados=${g.absenteismo_semana} media=${painel.totais.absenteismo} /></${CartaoGrafico}>
          <${CartaoGrafico} titulo="Situação da presença" subtitulo="Dias de trabalho do período">
            <${GraficoRosca} dados=${g.presenca} cores=${CORES_PRESENCA} rotuloCentro="dias" /></${CartaoGrafico}>
          ${resumido ? null : html`<${CartaoGrafico} titulo="Horas por operador" subtitulo="Trabalhadas / escaladas (10 com mais horas)"
            rodape=${html`<${LegendaSimples} itens=${[{ rotulo: 'Trabalhadas', cor: 'var(--wfm-g-marca)' }, { rotulo: 'Escaladas', cor: 'var(--wfm-g-neutro)' }]} />`}>
            <${GraficoBarrasSobrepostas} dados=${g.top_operadores.map((o) => ({ rotulo: o.operador, trabalhadas: o.trabalhadas, escaladas: o.escaladas }))} unidade="h"
              principal=${{ chave: 'trabalhadas', rotulo: 'Trabalhadas', cor: 'var(--wfm-g-marca)' }} referencia=${{ chave: 'escaladas', rotulo: 'Escaladas', cor: 'var(--wfm-g-neutro)' }} /></${CartaoGrafico}>`}
        </div>
      </section>

      ${resumido ? null : html`<section class="wfm-p-sessao" aria-label="Turnos, trocas e equipes">
        <div class="wfm-p-grade wfm-p-grade--2">
          <${CartaoGrafico} titulo="Horas escaladas por turno" subtitulo="Distribuição entre os turnos">
            <${GraficoBarrasH} dados=${g.horas_turno} series=${[{ chave: 'valor', rotulo: 'Horas', cor: 'var(--wfm-g-marca-clara)' }]} unidade="h" /></${CartaoGrafico}>
          <${CartaoGrafico} titulo="Trocas por situação" subtitulo="Pedidos do período">
            ${g.trocas_estado.length ? html`<${GraficoEmpilhada} dados=${g.trocas_estado} cores=${CORES_TROCA} />` : html`<p class="mon-muted">Nenhum pedido de troca no período.</p>`}</${CartaoGrafico}>
        </div>
        <div class="wfm-p-grade wfm-p-grade--1">
          <${CartaoGrafico} titulo="Comparação entre equipes" subtitulo="Horas trabalhadas e absenteísmo">
            ${g.equipes.length ? html`<div class="wfm-p-equipes"><table class="mon-tabela wfm-rel-t"><thead><tr><th>Equipe</th><th class="wfm-rel-num">Dias escalados</th><th class="wfm-rel-num">Faltas</th><th class="wfm-rel-num">Horas trabalhadas</th><th>Absenteísmo</th></tr></thead>
              <tbody>${g.equipes.map((e) => html`<tr key=${e.rotulo}><td>${e.rotulo}</td><td class="wfm-rel-num">${fmt(e.escalados)}</td><td class="wfm-rel-num">${fmt(e.faltas)}</td><td class="wfm-rel-num">${fmtHoras(e.horas)}</td>
                <td><span class="wfm-rel-minibarra"><i style=${{ width: `${Math.min(100, e.absenteismo || 0)}%` }}></i></span><span class="wfm-rel-num-inline">${e.absenteismo === null ? '—' : `${fmt(e.absenteismo, 1)}%`}</span></td></tr>`)}</tbody></table></div>` : html`<p class="mon-muted">Sem dados de equipes no período.</p>`}</${CartaoGrafico}>
        </div>
      </section>`}
    </div>`;
}

// ---------------------------------------------------------------------------------------------------- painel (redesign Fase 15)
// Aba Painel de Turnos e Plantões no desenho novo (amostra "Painel" da Fase 12). Os mesmos dados e gráficos de antes;
// só muda a casca: faixa de indicadores (até 5) e figuras `c-grafico`. O Painel antigo segue na página Relatórios e Históricos.
function notaIndicador(k) {
  if (k.chave === 'horas_trabalhadas') return '';
  if (k.variacao === null || k.variacao === undefined) return 'sem base de comparação';
  const anterior = k.anterior === null || k.anterior === undefined ? '' : ` · antes: ${k.unidade === 'h' ? horasDec(k.anterior) : `${fmt(k.anterior, k.unidade === '%' ? 1 : 0)}${k.unidade || ''}`}`;
  return `${k.variacao > 0 ? '▲ +' : k.variacao < 0 ? '▼ ' : '= '}${fmt(k.variacao, 1)}% vs. anterior${anterior}`;
}
function tomIndicador(k) {
  if (k.variacao === null || k.variacao === undefined || k.melhor === 'neutra' || !k.variacao) return '';
  const bom = (k.variacao > 0 && k.melhor === 'alta') || (k.variacao < 0 && k.melhor === 'baixa');
  return bom ? 'c-tom-sucesso' : 'c-tom-perigo';
}
function valorIndicador(k) {
  if (k.valor === null || k.valor === undefined) return '—';
  if (k.unidade === 'h') return horasDec(k.valor);
  return html`${fmt(k.valor, k.unidade === '%' ? 1 : 0)}${k.unidade ? html`<small>${k.unidade}</small>` : null}`;
}
function Figura({ titulo, nota = '', legenda = null, children }) {
  return html`<figure class="c-grafico">
    <div class="c-grafico-cab"><h2>${titulo}</h2>${legenda ? html`<span class="c-grafico-legenda">${legenda}</span>` : null}</div>
    ${children}
    ${nota ? html`<div class="c-grafico-rodape"><span>${nota}</span></div>` : null}
  </figure>`;
}
function PainelNovo({ painel, resumido = false }) {
  const g = painel.graficos;
  const semDados = !painel.totais.dias_escalados && !painel.totais.trocas;
  const kpis = painel.kpis.filter((k) => k.chave !== 'horas_escaladas');
  const escaladas = painel.kpis.find((k) => k.chave === 'horas_escaladas');
  const trabalhadas = painel.kpis.find((k) => k.chave === 'horas_trabalhadas');
  const pct = escaladas?.valor && trabalhadas?.valor !== null && trabalhadas?.valor !== undefined ? ` (${fmt((100 * trabalhadas.valor) / escaladas.valor, 0)}%)` : '';
  const cor = (n) => `var(--cor-grafico-${n})`;
  const leg = (itens) => itens.map(([r, c]) => html`<span key=${r}><i style=${{ background: c }}></i>${r}</span>`);
  // Sem dados no período: estado vazio padrão no lugar de eixos zerados (regras de gráfico do rebranding).
  const vazio = html`<${Estado} icone="chart-bar" titulo="Sem dados no período" />`;
  const soma = (lista, k) => (lista || []).reduce((t, x) => t + (Number(x?.[k]) || 0), 0);
  const temSerie = soma(g.serie_diaria, 'escalados') + soma(g.serie_diaria, 'presentes') + soma(g.serie_diaria, 'faltas') > 0;
  const temAbsenteismo = (g.absenteismo_semana || []).some((d) => d.valor) || !!painel.totais.absenteismo;
  const temPresenca = soma(g.presenca, 'valor') > 0;
  const temOperadores = soma(g.top_operadores, 'trabalhadas') + soma(g.top_operadores, 'escaladas') > 0;
  const temTurnos = soma(g.horas_turno, 'valor') > 0;
  return html`
    ${semDados ? html`<${Faixa} tom="informacao" icone="info">Não há dias de trabalho de escala publicada neste período. Os indicadores ficam zerados até uma escala ser publicada.<//>` : null}
    <div class="c-indicadores" aria-label="Indicadores do período">
      ${kpis.map((k) => html`<div key=${k.chave} class="c-indicador" title=${k.dica || ''}>
        <span class="c-ind-rotulo">${k.rotulo}</span>
        <span class="c-ind-valor">${valorIndicador(k)}</span>
        <span class=${`c-ind-nota ${tomIndicador(k)}`.trim()}>${k.chave === 'horas_trabalhadas' && escaladas ? `de ${horasDec(escaladas.valor || 0)} escaladas${pct}` : notaIndicador(k)}</span>
      </div>`)}
    </div>
    <div class="c-graficos c-graficos-wfm">
      <${Figura} titulo="Escalados × presentes por dia" nota="Barras cinza: escalados · linha: presentes · laranja: faltas"
        legenda=${temSerie ? leg([['Escalados', 'var(--wfm-g-neutro)'], ['Presentes', cor(1)], ['Faltas', cor(2)]]) : null}>
        ${temSerie ? html`<${GraficoSerieDiaria} serie=${g.serie_diaria} compacto=${true} />` : vazio}<//>
      <${Figura} titulo="Absenteísmo por dia da semana" nota="Faltas ÷ dias apurados · tracejado = média do período">
        ${temAbsenteismo ? html`<${GraficoColunas} dados=${g.absenteismo_semana} media=${painel.totais.absenteismo} compacto=${true} />` : vazio}<//>
      <${Figura} titulo="Situação da presença" nota="Dias de trabalho do período">
        ${temPresenca ? html`<${GraficoSituacao} dados=${g.presenca} cores=${CORES_PRESENCA} />` : vazio}<//>
      ${resumido ? null : html`<${Figura} titulo="Horas por operador" nota="Trabalhadas / escaladas · 10 com mais horas"
        legenda=${temOperadores ? leg([['Trabalhadas', cor(1)], ['Escaladas', 'var(--wfm-g-neutro)']]) : null}>
        ${temOperadores ? html`<${GraficoBarrasSobrepostas} dados=${g.top_operadores.map((o) => ({ rotulo: o.operador, trabalhadas: o.trabalhadas, escaladas: o.escaladas }))} unidade="h" fmtH=${horasDec}
          principal=${{ chave: 'trabalhadas', rotulo: 'Trabalhadas', cor: cor(1) }} referencia=${{ chave: 'escaladas', rotulo: 'Escaladas', cor: 'var(--wfm-g-neutro)' }} />` : vazio}<//>`}
      ${resumido ? null : html`<${Figura} titulo="Horas escaladas por turno" nota="Distribuição entre os turnos">
        ${temTurnos ? html`<${GraficoBarrasH} dados=${g.horas_turno} series=${[{ chave: 'valor', rotulo: 'Horas', cor: cor(1) }]} unidade="h" fmtH=${horasDec} />` : vazio}<//>`}
      ${resumido ? null : html`<${Figura} titulo="Trocas por situação" nota="Pedidos do período">
        ${soma(g.trocas_estado, 'valor') > 0 ? html`<${GraficoEmpilhada} dados=${g.trocas_estado} cores=${CORES_TROCA} />` : vazio}<//>`}
    </div>
    ${resumido || !g.equipes.length ? null : html`<section class="c-cartao" aria-labelledby="wfm-painel-equipes">
      <div class="c-cartao-cab"><h2 id="wfm-painel-equipes">Comparação entre equipes</h2></div>
      <div class="c-tabela-caixa"><table class="c-tabela">
        <thead><tr><th scope="col">Equipe</th><th scope="col" class="c-num">Dias escalados</th><th scope="col" class="c-num">Faltas</th><th scope="col" class="c-num">Horas trabalhadas</th><th scope="col" class="c-estica">Absenteísmo</th></tr></thead>
        <tbody>${g.equipes.map((e) => html`<tr key=${e.rotulo}><td class="c-forte">${e.rotulo}</td><td class="c-num">${fmt(e.escalados)}</td><td class="c-num">${fmt(e.faltas)}</td><td class="c-num">${horasDec(e.horas)}</td>
          <td class="c-estica"><span class="c-minibarra"><i style=${{ width: `${Math.min(100, e.absenteismo || 0)}%` }}></i></span> ${e.absenteismo === null ? '—' : `${fmt(e.absenteismo, 1)}%`}</td></tr>`)}</tbody>
      </table></div>
    </section>`}
    <p class="c-nota">Comparado com ${br(painel.anterior.ini)} a ${br(painel.anterior.fim)} (período imediatamente anterior, mesma duração).</p>`;
}

// ---------------------------------------------------------------------------------------------------- detalhe do operador
function DetalheOperador({ filtros, linha, onClose }) {
  const [dados, setDados] = useState(null);
  const [erro, setErro] = useState('');
  useEffect(() => {
    let vivo = true;
    const f = { ...filtros, id_operador: linha._id_operador };
    Promise.all([lerRelatorioWfm({ ...f, tipo: 'painel' }), lerRelatorioWfm({ ...f, tipo: 'presencas' })])
      .then(([p, d]) => { if (vivo) setDados({ painel: p.painel, dias: d }); })
      .catch((e) => { if (vivo) setErro(e?.message || 'Não foi possível carregar o detalhe.'); });
    return () => { vivo = false; };
  }, [filtros, linha._id_operador]);
  return html`<${ModalPadrao} aberto=${true} titulo=${`${linha.operador} — ${br(filtros.data_ini)} a ${br(filtros.data_fim)}`} onClose=${onClose} className="wfm-modal wfm-modal--largo">
    <div class="wfm-form-modal">
      ${erro ? html`<div class="mon-alerta mon-alerta--danger" role="alert">${erro}</div>` : !dados ? html`<${LoadingState} titulo="Carregando o detalhe" />` : html`
        <div class="wfm-rel-kpis">${dados.painel.kpis.map((k) => html`<${Indicador} key=${k.chave} k=${k} />`)}</div>
        <${CartaoGrafico} titulo="Dia a dia" subtitulo="Escalado × presente × falta"><${GraficoSerieDiaria} serie=${dados.painel.graficos.serie_diaria} /></${CartaoGrafico}>
        ${dados.dias.linhas.length ? html`<${TabelaDados} colunas=${dados.dias.colunas.filter((c) => ['data', 'turno', 'horario', 'horas_escaladas', 'status', 'horas_trabalhadas', 'observacao'].includes(c.chave))} linhas=${dados.dias.linhas} comTotais=${true} />`
          : html`<p class="mon-muted">Sem dias de trabalho neste período.</p>`}`}
    </div>
  </${ModalPadrao}>`;
}

// Campo de data de 46 px, no mesmo desenho dos campos de contexto: o valor aparece formatado e o <input type="date"> fica por cima, invisível.
function CampoData({ rotulo, valor, min, max, aoMudar }) {
  return html`<label class="mo-campo is-seletor">
    <span class="mo-campo-leg">${rotulo}</span>
    <span class="mo-campo-valor"><span class="mo-trunca">${br(valor) || '—'}</span><${Icone} nome="calendar_month" /></span>
    <input class="mo-campo-sel" type="date" aria-label=${rotulo} value=${valor} min=${min} max=${max} onClick=${(e) => e.target.showPicker?.()} onChange=${(e) => aoMudar(e.target.value)} />
  </label>`;
}

// ---------------------------------------------------------------------------------------------------- exportar
function MenuExportar({ desabilitado, ocupado, onExportar }) {
  const [aberto, setAberto] = useState(false);
  const raiz = useRef(null);
  useEffect(() => {
    if (!aberto) return undefined;
    const fora = (e) => { if (raiz.current && !raiz.current.contains(e.target)) setAberto(false); };
    const esc = (e) => { if (e.key === 'Escape') setAberto(false); };
    document.addEventListener('mousedown', fora);
    document.addEventListener('keydown', esc);
    return () => { document.removeEventListener('mousedown', fora); document.removeEventListener('keydown', esc); };
  }, [aberto]);
  const escolher = (formato) => { setAberto(false); onExportar(formato); };
  return html`
    <div class="wfm-menu" ref=${raiz}>
      <button type="button" class="btn btn-primary" disabled=${desabilitado || ocupado} aria-haspopup="menu" aria-expanded=${aberto} onClick=${() => setAberto(!aberto)}>
        <span class="material-symbols-outlined" aria-hidden="true">${IconeSvg('download')}</span>${ocupado ? 'Gerando…' : 'Exportar'}
      </button>
      ${aberto ? html`<div class="wfm-menu-lista" role="menu">
        <button type="button" role="menuitem" onClick=${() => escolher('xlsx')}><span class="material-symbols-outlined" aria-hidden="true">${IconeSvg('table_chart')}</span>Este relatório (Excel)</button>
        <button type="button" role="menuitem" onClick=${() => escolher('csv')}><span class="material-symbols-outlined" aria-hidden="true">${IconeSvg('description')}</span>Este relatório (CSV)</button>
        <button type="button" role="menuitem" onClick=${() => escolher('pdf')}><span class="material-symbols-outlined" aria-hidden="true">${IconeSvg('picture_as_pdf')}</span>Este relatório (PDF)</button>
        <button type="button" role="menuitem" onClick=${() => escolher('completo')}><span class="material-symbols-outlined" aria-hidden="true">${IconeSvg('folder_zip')}</span>Todos os relatórios (Excel)</button>
      </div>` : null}
    </div>`;
}

// ---------------------------------------------------------------------------------------------------- tela
export function TelaRelatorios({ contexto, operacao: operacaoRecebida, aoTrocarEscala, showToast, somentePainel = false }) {
  // Só escalas ativas entram nos relatórios. Se a escala recebida estiver desativada (ex.: a principal da operação foi
  // trocada por uma escala nova), usa a primeira ativa; antes a tela consultava a desativada e mostrava tudo zerado.
  const opcoesEscalas = (contexto?.operacoes || []).filter((o) => o.escala_ativa !== false).map((o) => [o.chave, o.nome]);
  const operacao = !opcoesEscalas.length || opcoesEscalas.some(([c]) => c === operacaoRecebida) ? operacaoRecebida : opcoesEscalas[0][0];
  const [visao, setVisao] = useState('painel');
  const [preset, setPreset] = useState('mes');
  const [[ini, fim], setIntervalo] = useState(() => PERIODOS.mes.calc());
  const [idOperador, setIdOperador] = useState('');
  const [operadores, setOperadores] = useState([]);
  const [rel, setRel] = useState(null);
  const [erro, setErro] = useState('');
  const [ocupado, setOcupado] = useState(false);
  const [busca, setBusca] = useState('');
  const [detalhe, setDetalhe] = useState(null);

  const intervaloValido = !!ini && !!fim && ini <= fim;
  const filtros = useMemo(() => ({ operacao, data_ini: ini, data_fim: fim, id_operador: idOperador || undefined }), [operacao, ini, fim, idOperador]);

  const carregar = useCallback(async () => {
    if (!operacao || !intervaloValido) return;
    setErro('');
    try {
      const r = await lerRelatorioWfm({ ...filtros, tipo: visao });
      setRel(r);
      if (!idOperador && r.operadores?.length) setOperadores(r.operadores);
    } catch (e) { setRel(null); setErro(e?.message || 'Não foi possível gerar o relatório.'); }
  }, [filtros, visao, operacao, intervaloValido, idOperador]);
  useEffect(() => { setRel(null); carregar(); }, [carregar]);
  // Trocar de escala zera o filtro de operador (a lista de pessoas é outra).
  useEffect(() => { setIdOperador(''); setOperadores([]); }, [operacao]);

  const escolherPreset = (chave) => { setPreset(chave); if (chave !== 'personalizado') setIntervalo(PERIODOS[chave].calc()); };
  const exportar = async (formato) => {
    setOcupado(true);
    try {
      baixarArquivo(await exportarRelatorioWfm({ ...filtros, tipo: formato === 'completo' ? 'completo' : visao, formato: formato === 'csv' || formato === 'pdf' ? formato : 'xlsx' }));
      showToast?.('Relatório gerado.', 'success');
    } catch (e) { showToast?.(e?.message || 'Não foi possível exportar.', 'error'); } finally { setOcupado(false); }
  };

  const linhas = useMemo(() => {
    const todas = rel?.linhas || [];
    const termo = busca.trim().toLowerCase();
    return termo ? todas.filter((l) => Object.entries(l).some(([k, v]) => !k.startsWith('_') && String(v ?? '').toLowerCase().includes(termo))) : todas;
  }, [rel, busca]);
  const visaoAtual = VISOES.find((v) => v.id === visao);
  const ehPainel = visao === 'painel';

  const opcoesPeriodo = [...Object.entries(PERIODOS).map(([k, p]) => [k, p.rotulo]), ['personalizado', 'Personalizado']];
  const opcoesOperador = [['', 'Todos'], ...operadores.map((o) => [String(o.id_usuario), o.nome])];
  const [calculoAberto, setCalculoAberto] = useState(false);
  useEffect(() => { setCalculoAberto(false); }, [visao]);

  if (somentePainel) {
    return html`
      <main class="c-pagina c-conteudo">
        <${CabPagina} titulo="Painel" descricao="Indicadores do período comparados ao período anterior. Os relatórios em planilha ficam em Relatórios e Históricos."
          acoes=${html`<${MenuAcoes} rotulo="Exportar" texto=${ocupado ? 'Gerando…' : 'Exportar'} icone="tray-arrow-down" classeBotao="c-botao c-botao--secundario c-botao--compacto"
            acoes=${[
              { label: 'Este relatório (Excel)', icon: 'table', disabled: ocupado || !intervaloValido || !operacao, onClick: () => exportar('xlsx') },
              { label: 'Este relatório (CSV)', icon: 'file-text', disabled: ocupado || !intervaloValido || !operacao, onClick: () => exportar('csv') },
              { label: 'Este relatório (PDF)', icon: 'file-text', disabled: ocupado || !intervaloValido || !operacao, onClick: () => exportar('pdf') },
              { label: 'Todos os relatórios (Excel)', icon: 'file-zip', disabled: ocupado || !intervaloValido || !operacao, onClick: () => exportar('completo') },
            ]} />`} />
        <div class="c-tabela-caixa">
          <div class="c-filtros c-filtros--suave c-filtros--quebra">
            ${opcoesEscalas.length > 1 ? html`<select class="c-entrada c-entrada--compacta" aria-label="Escala / operação" value=${operacao} onChange=${(e) => aoTrocarEscala?.(e.target.value)}>${opcoesEscalas.map(([v, r]) => html`<option key=${v} value=${v}>${r}</option>`)}</select>` : null}
            <select class="c-entrada c-entrada--compacta" aria-label="Período" value=${preset} onChange=${(e) => escolherPreset(e.target.value)}>${opcoesPeriodo.map(([v, r]) => html`<option key=${v} value=${v}>${r}</option>`)}</select>
            <input class="c-entrada c-entrada--compacta" type="date" aria-label="De" value=${ini} max=${fim || undefined} onChange=${(e) => { setPreset('personalizado'); setIntervalo([e.target.value, fim]); }} />
            <input class="c-entrada c-entrada--compacta" type="date" aria-label="Até" value=${fim} min=${ini || undefined} onChange=${(e) => { setPreset('personalizado'); setIntervalo([ini, e.target.value]); }} />
            <select class="c-entrada c-entrada--compacta" aria-label="Operador" value=${idOperador} onChange=${(e) => setIdOperador(e.target.value)}>${opcoesOperador.map(([v, r]) => html`<option key=${v} value=${v}>${v ? r : 'Todos os operadores'}</option>`)}</select>
            <button type="button" class="c-botao c-botao--texto c-botao--compacto c-fim" disabled=${!rel || rel.tipo !== visao || null} onClick=${() => setCalculoAberto(true)}><${Ic} nome="info" />Como é calculado</button>
          </div>
          ${!intervaloValido ? html`<${Estado} titulo="A data inicial precisa ser anterior ou igual à final." />`
            : erro ? html`<${Estado} titulo=${erro} rotuloAcao="Tentar de novo" aoAcao=${carregar} />`
            : !rel || rel.tipo !== visao ? html`<${Esqueleto} linhas=${3} />` : null}
        </div>
        ${intervaloValido && !erro && rel && rel.tipo === visao ? html`<${PainelNovo} painel=${rel.painel} resumido=${!!idOperador} />` : null}
      </main>
      ${calculoAberto && rel ? html`<${Janela} titulo="Como é calculado" onClose=${() => setCalculoAberto(false)}>
        <div class="c-janela-corpo">
          <ul class="c-lista-calculo">${(rel.calculo || []).map((c, i) => html`<li key=${i}>${c}</li>`)}</ul>
          <p class="c-ajuda">Gerado em ${new Date(rel.gerado_em).toLocaleString('pt-BR')} · escopo do seu perfil aplicado pelo servidor.</p>
        </div>
      <//>` : null}`;
  }

  return html`
    <div class="mo-contexto cx-fixo wfm-rel2-filtros">
      <${ContextField} rotulo="Escala / operação" valor=${operacao} opcoes=${opcoesEscalas} aoMudar=${(v) => aoTrocarEscala?.(v)} ocultar=${opcoesEscalas.length <= 1} />
      <${ContextField} rotulo="Período" valor=${preset} opcoes=${opcoesPeriodo} aoMudar=${escolherPreset} />
      <${CampoData} rotulo="De" valor=${ini} max=${fim || undefined} aoMudar=${(v) => { setPreset('personalizado'); setIntervalo([v, fim]); }} />
      <${CampoData} rotulo="Até" valor=${fim} min=${ini || undefined} aoMudar=${(v) => { setPreset('personalizado'); setIntervalo([ini, v]); }} />
      <${ContextField} rotulo="Operador" valor=${idOperador} opcoes=${opcoesOperador} aoMudar=${setIdOperador} />
      ${somentePainel ? null : html`<div class="mo-contexto-fim"><${MenuExportar} desabilitado=${!intervaloValido || !operacao} ocupado=${ocupado} onExportar=${exportar} /></div>`}
    </div>

    <section class="mo-card-escala cx-cresce wfm-rel2" aria-label="Relatórios">
      <div class="mo-subabas cx-fixo wfm-rel2-abas">
        ${somentePainel ? html`<span></span>` : html`<${AbasConsole} prefixo="wfmrel" rotulo="Relatórios" variante="sublinhada" ativa=${visao} aoMudar=${(id) => { setVisao(id); setBusca(''); }}
          itens=${VISOES.map((v) => ({ id: v.id, rotulo: v.rotulo, icone: v.icone }))} />`}
        <button type="button" class="mo-btn mo-btn--neutro mo-btn--34 wfm-rel2-calc" aria-expanded=${calculoAberto} aria-controls="wfm-rel-calculo" disabled=${!rel || rel.tipo !== visao} onClick=${() => setCalculoAberto(!calculoAberto)}><${Icone} nome="info" />Como é calculado</button>
      </div>

      <div class=${`wfm-rel2-corpo cx-cresce ${ehPainel ? 'is-painel' : ''}`} role="tabpanel" id=${idPainel('wfmrel', visao)} aria-labelledby=${idAba('wfmrel', visao)}>
        ${!intervaloValido ? html`<div class="mon-alerta mon-alerta--danger" role="alert">A data inicial precisa ser anterior ou igual à final.</div>`
          : erro ? html`<div class="mon-alerta mon-alerta--danger" role="alert">${erro}</div>`
          : !rel || rel.tipo !== visao ? html`<${LoadingState} titulo="Gerando o relatório" />`
          : ehPainel ? html`<${Painel} painel=${rel.painel} resumido=${!!idOperador} />` : html`
            <div class="wfm-rel-kpis wfm-rel2-resumo">${(rel.resumo || []).map((k) => html`<div key=${k.rotulo} class="wfm-rel-kpi" title=${k.dica || ''}>
              <span>${k.rotulo}</span><strong>${k.valor === null || k.valor === undefined ? '—' : fmt(k.valor, Number.isInteger(k.valor) ? 0 : 2)}${k.valor !== null && k.valor !== undefined && k.unidade ? html`<small>${k.unidade}</small>` : null}</strong></div>`)}</div>
            <div class="wfm-rel-barra">
              <p class="mon-muted">${visaoAtual?.dica}. ${fmt(linhas.length)} linha(s).</p>
              <label class="wfm-rel-busca"><span class="material-symbols-outlined" aria-hidden="true">${IconeSvg('search')}</span>
                <input class="form-control" type="search" placeholder="Filtrar linhas" value=${busca} onInput=${(e) => setBusca(e.target.value)} aria-label="Filtrar linhas do relatório" /></label>
            </div>
            ${linhas.length ? html`<${TabelaDados} key=${visao} colunas=${rel.colunas} linhas=${linhas} comTotais=${!!visaoAtual?.totais} onLinha=${visao === 'resumo' ? setDetalhe : undefined} />`
              : html`<${EmptyState} icon="analytics" title="Sem dados no período" text=${busca ? 'Nenhuma linha corresponde ao filtro.' : 'Não há registros para esta escala no período escolhido. Meses sem escala publicada não geram horas.'} />`}`}
      </div>

      ${calculoAberto && rel ? html`<${PainelFlutuante} id="wfm-rel-calculo" posicao="cima" largura=${430} titulo="Como é calculado" aoFechar=${() => setCalculoAberto(false)}>
        <div class="wfm-rel2-calculo">
          <ul>${(rel.calculo || []).map((c, i) => html`<li key=${i}>${c}</li>`)}</ul>
          <p class="mon-muted">Gerado em ${new Date(rel.gerado_em).toLocaleString('pt-BR')} · escopo do seu perfil aplicado pelo servidor.</p>
        </div></${PainelFlutuante}>` : null}
    </section>
    ${detalhe ? html`<${DetalheOperador} filtros=${filtros} linha=${detalhe} onClose=${() => setDetalhe(null)} />` : null}`;
}


// Painel de indicadores para a página "Relatórios e Históricos" (duplicado: a aba Painel do WFM continua com o mesmo componente).
export function PainelWfmHub({ operacao, ini, fim, idOperador = '' }) {
  const [rel, setRel] = useState(null);
  const [erro, setErro] = useState('');
  useEffect(() => {
    let ativo = true;
    setRel(null); setErro('');
    if (!operacao || !ini || !fim || ini > fim) return undefined;
    lerRelatorioWfm({ operacao, data_ini: ini, data_fim: fim, id_operador: idOperador || undefined, tipo: 'painel' })
      .then((r) => { if (ativo) setRel(r); })
      .catch((e) => { if (ativo) setErro(e?.message || 'Não foi possível gerar o painel.'); });
    return () => { ativo = false; };
  }, [operacao, ini, fim, idOperador]);
  if (!operacao) return html`<${EmptyState} icon="calendar_month" title="Escolha uma escala" text="Selecione a escala / operação para ver o painel." />`;
  if (ini > fim) return html`<div class="mon-alerta mon-alerta--danger" role="alert">A data inicial precisa ser anterior ou igual à final.</div>`;
  if (erro) return html`<div class="mon-alerta mon-alerta--danger" role="alert">${erro}</div>`;
  if (!rel?.painel) return html`<${LoadingState} titulo="Gerando o painel" />`;
  return html`<${Painel} painel=${rel.painel} resumido=${!!idOperador} />`;
}

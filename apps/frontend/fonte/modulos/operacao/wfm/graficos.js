import { html, useEffect, useRef, useState } from '../../../infraestrutura-react.js?v=20261208-treinamento-provas';

// Gráficos dos Relatórios do WFM, em SVG/CSS puro (sem biblioteca). Cores vêm de variáveis CSS (`--wfm-g-*`, em wfm.css),
// nunca fixas aqui; cada gráfico traz rótulos e valores em texto (legenda/tabela), então nenhuma informação depende só da cor.

const nf = (v, casas = 0) => Number(v).toLocaleString('pt-BR', { minimumFractionDigits: casas, maximumFractionDigits: casas });
export const fmt = nf;
// Horas decimais -> "hh:mm:ss" (usado quando a unidade do gráfico é 'h').
const hms = (v) => {
  const t = Math.round((Number(v) || 0) * 3600);
  const p = (n) => String(n).padStart(2, '0');
  return `${p(Math.floor(t / 3600))}:${p(Math.floor((t % 3600) / 60))}:${p(t % 60)}`;
};

// Máximo "redondo" para o eixo (1, 2, 5 × 10^n).
function maximoBonito(v) {
  if (!v || v <= 0) return 1;
  const exp = 10 ** Math.floor(Math.log10(v));
  const f = v / exp;
  return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10) * exp;
}

// Eixo com marcas INTEIRAS e sem repetir (regras de gráfico do rebranding): até 4 intervalos de 1, 2, 5 × 10^n.
// Máximo 0 ou 1 → eixo 0–1.
export function escalaInteira(valorMax) {
  const v = Math.max(0, Number(valorMax) || 0);
  if (v <= 1) return { max: 1, ticks: [0, 1] };
  const bruto = v / 4;
  const exp = 10 ** Math.floor(Math.log10(bruto));
  const f = bruto / exp;
  const passo = Math.max(1, (f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10) * exp);
  const max = Math.ceil(v / passo) * passo;
  const ticks = [];
  for (let t = 0; t <= max + 1e-9; t += passo) ticks.push(t);
  return { max, ticks };
}

// Largura real do contêiner: o SVG é desenhado 1:1 (1 unidade = 1 px), então o texto dos eixos fica sempre em 12 px.
function useLargura(padrao) {
  const ref = useRef(null);
  const [largura, setLargura] = useState(padrao);
  useEffect(() => {
    const el = ref.current;
    if (!el) return undefined;
    const medir = () => { const w = Math.round(el.clientWidth); if (w > 0) setLargura(w); };
    medir();
    if (typeof ResizeObserver === 'undefined') return undefined;
    const ro = new ResizeObserver(medir);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return [ref, largura];
}

// Com períodos longos, agrupa a série diária em blocos de 7 dias para o gráfico continuar legível.
export function agruparSerie(serie, limite = 62) {
  if (serie.length <= limite) return serie;
  const blocos = [];
  for (let i = 0; i < serie.length; i += 7) {
    const fatia = serie.slice(i, i + 7);
    const soma = (k) => fatia.reduce((t, x) => t + (x[k] || 0), 0);
    blocos.push({ rotulo: `${fatia[0].rotulo}–${fatia[fatia.length - 1].rotulo}`, escalados: soma('escalados'), presentes: soma('presentes'), faltas: soma('faltas'), atestados: soma('atestados'), sem: soma('sem'), horas: soma('horas') });
  }
  return blocos;
}

function Legenda({ itens }) {
  return html`<ul class="wfm-g-legenda">${itens.map((i) => html`<li key=${i.rotulo}><span class="wfm-g-chip" style=${{ background: i.cor }}></span>${i.rotulo}${i.valor !== undefined ? html`<b>${i.valor}</b>` : null}</li>`)}</ul>`;
}

// 1. Evolução diária: barras de escalados (fundo), linha de presentes e barras de faltas.
export function GraficoSerieDiaria({ serie, compacto = false }) {
  const dados = agruparSerie(serie);
  const [ref, largura] = useLargura(compacto ? 640 : 720);
  const altura = compacto ? 176 : 240, ml = 40, mr = 8, mt = 8, mb = 24;
  const { max, ticks } = escalaInteira(Math.max(0, ...dados.map((d) => Math.max(d.escalados, d.presentes))));
  const w = largura - ml - mr, h = altura - mt - mb;
  const passo = w / dados.length;
  const y = (v) => mt + h - (v / max) * h;
  const x = (i) => ml + passo * i + passo / 2;
  const linha = dados.map((d, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(d.presentes).toFixed(1)}`).join(' ');
  // Rótulos do eixo X sem encavalar: no máximo um a cada ~48 px.
  const cadaN = Math.max(1, Math.ceil(dados.length / Math.max(1, Math.floor(w / 48))));
  const larguraBarra = Math.max(2, Math.min(24, passo * 0.6));
  return html`
    <div class="wfm-g-medida" ref=${ref}>
      <svg viewBox=${`0 0 ${largura} ${altura}`} width=${largura} height=${altura} class="wfm-g-svg wfm-g-svg--real" role="img" aria-label="Escalados, presentes e faltas por dia">
        ${ticks.map((t) => html`<g key=${t}><line x1=${ml} x2=${largura - mr} y1=${y(t)} y2=${y(t)} class="wfm-g-grade" /><text x=${ml - 8} y=${y(t) + 4} class="wfm-g-eixo" text-anchor="end">${nf(t)}</text></g>`)}
        ${dados.map((d, i) => html`<g key=${i}>
          <rect x=${x(i) - larguraBarra / 2} y=${y(d.escalados)} width=${larguraBarra} height=${Math.max(0, mt + h - y(d.escalados))} class="wfm-g-escalados" rx="2"><title>${d.rotulo}: ${d.escalados} escalado(s), ${d.presentes} presente(s), ${d.faltas} falta(s)</title></rect>
          ${d.faltas ? html`<rect x=${x(i) - larguraBarra / 2} y=${y(d.faltas)} width=${larguraBarra} height=${Math.max(0, mt + h - y(d.faltas))} class="wfm-g-faltas" rx="2" />` : null}
          ${i % cadaN === 0 ? html`<text x=${x(i)} y=${altura - 8} class="wfm-g-eixo" text-anchor="middle">${d.rotulo}</text>` : null}
        </g>`)}
        <path d=${linha} class="wfm-g-linha" fill="none" />
        ${dados.length <= 40 ? dados.map((d, i) => html`<circle key=${i} cx=${x(i)} cy=${y(d.presentes)} r="3" class="wfm-g-ponto" />`) : null}
      </svg>
      ${compacto ? null : html`<${LegendaSerieDiaria} />`}
    </div>`;
}

export const LegendaSerieDiaria = () => html`<${Legenda} itens=${[{ rotulo: 'Escalados', cor: 'var(--wfm-g-neutro)' }, { rotulo: 'Presentes', cor: 'var(--wfm-g-marca)' }, { rotulo: 'Faltas', cor: 'var(--wfm-g-perigo)' }]} />`;

// 2 e 5. Rosca com total no centro e legenda com valor e percentual.
export function GraficoRosca({ dados, cores, centro, rotuloCentro, compacto = false }) {
  const total = dados.reduce((t, d) => t + d.valor, 0);
  const r = 44, c = 2 * Math.PI * r;
  let acumulado = 0;
  const itens = dados.map((d, i) => ({ ...d, cor: cores[i % cores.length] }));
  return html`
    <div class=${`wfm-g-rosca ${compacto ? 'wfm-g-rosca--compacta' : ''}`}>
      <svg viewBox="0 0 120 120" class="wfm-g-svg-rosca" role="img" aria-label=${itens.map((i) => `${i.rotulo}: ${i.valor}`).join(', ') || 'Sem dados'}>
        <circle cx="60" cy="60" r=${r} class="wfm-g-trilho" fill="none" stroke-width="16" />
        ${total ? itens.filter((i) => i.valor > 0).map((i) => {
          const len = (i.valor / total) * c;
          const el = html`<circle key=${i.rotulo} cx="60" cy="60" r=${r} fill="none" stroke-width="16" stroke=${i.cor} stroke-dasharray=${`${len} ${c - len}`} stroke-dashoffset=${-acumulado} transform="rotate(-90 60 60)"><title>${i.rotulo}: ${nf(i.valor)} (${nf((100 * i.valor) / total, 1)}%)</title></circle>`;
          acumulado += len;
          return el;
        }) : null}
        <text x="60" y="58" text-anchor="middle" class="wfm-g-centro">${centro ?? nf(total)}</text>
        <text x="60" y="74" text-anchor="middle" class="wfm-g-centro-sub">${rotuloCentro || 'total'}</text>
      </svg>
      <${Legenda} itens=${itens.map((i) => ({ rotulo: i.rotulo, cor: i.cor, valor: `${nf(i.valor)}${total ? ` · ${nf((100 * i.valor) / total, 0)}%` : ''}` }))} />
    </div>`;
}

// 3 e 6. Barras horizontais, simples ou agrupadas (séries). `series`: [{ chave, rotulo, cor }].
export function GraficoBarrasH({ dados, series, unidade = '', fmtH = hms }) {
  if (!dados.length) return null;
  const max = Math.max(1, ...dados.flatMap((d) => series.map((s) => d[s.chave] || 0)));
  return html`
    <div>
      <ul class="wfm-g-barras">
        ${dados.map((d) => html`<li key=${d.rotulo}>
          <span class="wfm-g-barras-rotulo" title=${d.rotulo}>${d.rotulo}</span>
          <span class="wfm-g-barras-trilha">${series.map((s) => html`<span key=${s.chave} class="wfm-g-barra" style=${{ width: `${Math.max(2, ((d[s.chave] || 0) / max) * 100)}%`, background: s.cor }} title=${`${s.rotulo}: ${unidade === 'h' ? fmtH(d[s.chave]) : `${nf(d[s.chave] || 0, 2)}${unidade}`}`}></span>`)}</span>
          <span class="wfm-g-barras-valor">${series.map((s) => (unidade === 'h' ? fmtH(d[s.chave]) : nf(d[s.chave] || 0, 0))).join(' / ')}${unidade === 'h' ? '' : unidade}</span>
        </li>`)}
      </ul>
      ${series.length > 1 ? html`<${Legenda} itens=${series.map((s) => ({ rotulo: s.rotulo, cor: s.cor }))} />` : null}
    </div>`;
}

// 3b. Barra fina sobreposta: o valor principal (azul) sobre o total de referência (cinza). Mostra "6,3 / 171,0h" em texto.
export function GraficoBarrasSobrepostas({ dados, unidade = '', principal, referencia, fmtH = hms }) {
  if (!dados.length) return null;
  const max = Math.max(1, ...dados.map((d) => d[referencia.chave] || 0), ...dados.map((d) => d[principal.chave] || 0));
  return html`
    <ul class="wfm-g-barras wfm-g-barras--finas">
      ${dados.map((d) => html`<li key=${d.rotulo}>
        <span class="wfm-g-barras-rotulo" title=${d.rotulo}>${d.rotulo}</span>
        <span class="wfm-g-barras-sobre" title=${`${principal.rotulo}: ${unidade === 'h' ? fmtH(d[principal.chave]) : `${nf(d[principal.chave] || 0, 2)}${unidade}`} · ${referencia.rotulo}: ${unidade === 'h' ? fmtH(d[referencia.chave]) : `${nf(d[referencia.chave] || 0, 2)}${unidade}`}`}>
          <span class="wfm-g-sobre-ref" style=${{ width: `${Math.max(2, ((d[referencia.chave] || 0) / max) * 100)}%`, background: referencia.cor }}></span>
          <span class="wfm-g-sobre-princ" style=${{ width: `${Math.max(1, ((d[principal.chave] || 0) / max) * 100)}%`, background: principal.cor }}></span></span>
        <span class="wfm-g-barras-valor">${unidade === 'h' ? `${fmtH(d[principal.chave])} / ${fmtH(d[referencia.chave])}` : `${nf(d[principal.chave] || 0, 1)} / ${nf(d[referencia.chave] || 0, 1)}${unidade}`}</span>
      </li>`)}
    </ul>`;
}

export const LegendaSimples = ({ itens }) => html`<${Legenda} itens=${itens} />`;

// 4. Colunas (absenteísmo por dia da semana), com a média como linha de referência.
export function GraficoColunas({ dados, media, compacto = false }) {
  const [ref, largura] = useLargura(compacto ? 320 : 360);
  const altura = compacto ? 176 : 200, ml = 40, mr = 8, mt = 16, mb = 24;
  const valores = dados.map((d) => d.valor || 0);
  const { max, ticks } = escalaInteira(Math.max(0, ...valores, media || 0));
  const w = largura - ml - mr, h = altura - mt - mb, passo = w / dados.length;
  const y = (v) => mt + h - (v / max) * h;
  return html`
    <div class="wfm-g-medida" ref=${ref}><svg viewBox=${`0 0 ${largura} ${altura}`} width=${largura} height=${altura} class="wfm-g-svg wfm-g-svg--real" role="img" aria-label="Absenteísmo por dia da semana">
      ${ticks.map((t) => html`<g key=${t}><line x1=${ml} x2=${largura - mr} y1=${y(t)} y2=${y(t)} class="wfm-g-grade" /><text x=${ml - 6} y=${y(t) + 4} class="wfm-g-eixo" text-anchor="end">${nf(t)}%</text></g>`)}
      ${dados.map((d, i) => {
        const v = d.valor || 0;
        const bw = Math.min(28, passo * 0.6);
        return html`<g key=${d.rotulo}>
          <rect x=${ml + passo * i + (passo - bw) / 2} y=${y(v)} width=${bw} height=${Math.max(0, mt + h - y(v))} class=${d.valor === null ? 'wfm-g-vazio' : 'wfm-g-coluna'} rx="3"><title>${d.rotulo}: ${d.valor === null ? 'sem dados apurados' : `${nf(d.valor, 1)}% (${d.faltas} falta(s) em ${d.apurados} dia(s) apurados)`}</title></rect>
          ${d.valor !== null ? html`<text x=${ml + passo * i + passo / 2} y=${y(v) - 4} class="wfm-g-valor" text-anchor="middle">${nf(d.valor, 1)}</text>` : null}
          <text x=${ml + passo * i + passo / 2} y=${altura - 8} class="wfm-g-eixo" text-anchor="middle">${d.rotulo}</text>
        </g>`;
      })}
      ${media ? html`<g><line x1=${ml} x2=${largura - mr} y1=${y(media)} y2=${y(media)} class="wfm-g-media" /><text x=${largura - mr} y=${y(media) - 4} class="wfm-g-eixo" text-anchor="end">média ${nf(media, 1)}%</text></g>` : null}
    </svg></div>`;
}

// 7. Barra empilhada única (partes de um todo), usada nas trocas por situação.
export function GraficoEmpilhada({ dados, cores }) {
  const total = dados.reduce((t, d) => t + d.valor, 0);
  if (!total) return null;
  return html`
    <div>
      <div class="wfm-g-empilhada" role="img" aria-label=${dados.map((d) => `${d.rotulo}: ${d.valor}`).join(', ')}>
        ${dados.map((d, i) => html`<span key=${d.rotulo} style=${{ width: `${(100 * d.valor) / total}%`, background: cores[i % cores.length] }} title=${`${d.rotulo}: ${d.valor}`}></span>`)}
      </div>
      <${Legenda} itens=${dados.map((d, i) => ({ rotulo: d.rotulo, cor: cores[i % cores.length], valor: nf(d.valor) }))} />
    </div>`;
}

// Situação da presença em barra (pedido do Paulo, 15/11/2026): uma barra 100% na largura do cartão e, embaixo, um bloco por
// situação com o número e a porcentagem. Ocupa o cartão inteiro, sem o vazio que a rosca deixava ao lado.
export function GraficoSituacao({ dados, cores, unidade = 'dias' }) {
  const total = dados.reduce((t, d) => t + (Number(d.valor) || 0), 0);
  if (!total) return null;
  const itens = dados.map((d, i) => ({ ...d, cor: cores[i % cores.length], pct: (100 * (Number(d.valor) || 0)) / total }));
  return html`
    <div class="wfm-g-situacao">
      <div class="wfm-g-situacao-total"><strong>${nf(total)}</strong> ${unidade}</div>
      <div class="wfm-g-empilhada wfm-g-situacao-barra" role="img" aria-label=${itens.map((i) => `${i.rotulo}: ${nf(i.valor)} (${nf(i.pct, 0)}%)`).join(', ')}>
        ${itens.filter((i) => i.valor > 0).map((i) => html`<span key=${i.rotulo} style=${{ width: `${i.pct}%`, background: i.cor }} title=${`${i.rotulo}: ${nf(i.valor)} (${nf(i.pct, 1)}%)`}></span>`)}
      </div>
      <ul class="wfm-g-situacao-itens">
        ${itens.map((i) => html`<li key=${i.rotulo}>
          <span class="wfm-g-situacao-rotulo"><i style=${{ background: i.cor }}></i>${i.rotulo}</span>
          <span class="wfm-g-situacao-valor">${nf(i.valor)}<small>${nf(i.pct, 0)}%</small></span>
        </li>`)}
      </ul>
    </div>`;
}

export function CartaoGrafico({ titulo, subtitulo, children, largo = false, acoes = null, compacto = false, rodape = null, className = '' }) {
  return html`<section class=${`wfm-g-cartao ${largo ? 'is-largo' : ''} ${compacto ? 'wfm-g-cartao--compacto' : ''} ${className}`}>
    <header><div class="wfm-g-cab-txt"><h4>${titulo}</h4>${subtitulo ? html`<p class="mon-muted" title=${subtitulo}>${subtitulo}</p>` : null}</div>${acoes ? html`<div class="wfm-g-cab-acoes">${acoes}</div>` : null}</header>
    <div class="wfm-g-corpo">${children}</div>${rodape ? html`<footer class="wfm-g-rodape">${rodape}</footer>` : null}</section>`;
}

// Prova do operador e resultados. Gabarito, prazo e correção ficam no servidor.
import { html, useEffect, useRef, useState } from '../../infraestrutura-react.js?v=20261208-treinamento-provas';
import { IconeSvg } from '../../ui/icone.js?v=20261208-treinamento-provas';
import {
  enviarProva, iniciarProva, lerMinhaProva, lerResultadoProva, liberarSegundaProva,
  listarMinhasProvas, listarResultadosProvas, salvarRascunhoProva,
} from '../../services/api/onboarding.js?v=20261208-treinamento-provas';
import { corTreinamento } from './apresentacao.js?v=20261208-chamada-escala';

// Mesma regra de saída do Conecta Provas.
const AVISO_SAIDA = 'Se você sair agora, a prova será encerrada com o que está marcado e esta tentativa não poderá ser refeita. Deseja sair?';

const numero = (valor) => Number(valor).toLocaleString('pt-BR', { minimumFractionDigits: 1, maximumFractionDigits: 1 });
const dataBr = (iso) => String(iso || '').slice(0, 10).split('-').reverse().join('/');
const dataHora = (iso) => `${String(iso).slice(8, 10)}/${String(iso).slice(5, 7)} ${String(iso).slice(11, 16)}`;
const plural = (n) => `${n} ${n === 1 ? 'ponto' : 'pontos'}`;
const chaveDe = (r) => `${r.id_item}-${r.id_onboarding}`;
const media = (lista) => lista.reduce((s, v) => s + v, 0) / lista.length;
const situacao = (nota, minima) => (nota >= minima
  ? html`<strong class="tw-ok">Aprovado</strong>`
  : html`<strong class="tw-falha">Abaixo da mínima</strong>`);

function Prova({ prova, onFim }) {
  const { questoes } = prova;
  const [atual, setAtual] = useState(0);
  const [respostas, setRespostas] = useState(() => questoes.map(() => null));
  const [segundos, setSegundos] = useState(prova.segundos);
  const [erro, setErro] = useState('');
  const marcadas = useRef(respostas);
  const encerrada = useRef(false);
  const rascunho = useRef(Promise.resolve());

  const encerrar = async (saida = false) => {
    if (encerrada.current) return;
    encerrada.current = true;
    try {
      await enviarProva(prova.id_tentativa, marcadas.current, saida);
      onFim(saida);
    } catch (e) {
      encerrada.current = false;
      setErro(e?.message || 'Não foi possível enviar a prova. Tente novamente.');
    }
  };
  const sair = () => { if (window.confirm(AVISO_SAIDA)) encerrar(true); };

  useEffect(() => {
    const fim = Date.now() + prova.segundos * 1000;
    const relogio = setInterval(() => setSegundos(Math.max(0, Math.round((fim - Date.now()) / 1000))), 1000);
    const voltar = () => {
      if (encerrada.current) return;
      if (!window.confirm(AVISO_SAIDA)) {
        window.history.pushState({ provaTreinamento: true }, '', window.location.href);
        return;
      }
      encerrar(true);
    };
    const avisar = (event) => {
      event.preventDefault();
      event.returnValue = AVISO_SAIDA;
      return AVISO_SAIDA;
    };
    const aoFechar = () => { enviarProva(prova.id_tentativa, marcadas.current, true).catch(() => {}); };
    window.history.pushState({ provaTreinamento: true }, '', window.location.href);
    window.addEventListener('beforeunload', avisar);
    window.addEventListener('pagehide', aoFechar);
    window.addEventListener('popstate', voltar);
    window.addEventListener('hashchange', voltar);
    return () => {
      clearInterval(relogio);
      window.removeEventListener('beforeunload', avisar);
      window.removeEventListener('pagehide', aoFechar);
      window.removeEventListener('popstate', voltar);
      window.removeEventListener('hashchange', voltar);
    };
  }, []);
  useEffect(() => { if (segundos === 0) encerrar(); }, [segundos]);

  const marcar = (alternativa) => {
    const proximas = respostas.map((r, i) => (i === atual ? alternativa : r));
    marcadas.current = proximas;
    setRespostas(proximas);
    // Em fila, para uma gravação antiga não chegar depois da nova.
    rascunho.current = rascunho.current.then(() => salvarRascunhoProva(prova.id_tentativa, proximas)).catch(() => {});
  };
  const questao = questoes[atual];
  const ultima = atual === questoes.length - 1;
  const tempo = `${String(Math.floor(segundos / 60)).padStart(2, '0')}:${String(segundos % 60).padStart(2, '0')}`;

  return html`
    <div class=${`tw-tela ${corTreinamento(prova.id_trilha)}`} role="dialog" aria-modal="true" aria-label="Prova">
      <div class="tw-barra"></div>
      <header class="tw-janela-topo tw-tela-topo">
        <span class="tw-selo">Questão ${atual + 1} de ${questoes.length}</span>
        <h2><span class="c-ajuda">${prova.treinamento}</span> ${prova.modulo}</h2>
        <span class="tw-tempo" role="timer" aria-label="Tempo restante">${tempo}</span>
        <button type="button" class="c-botao c-botao--texto c-botao--icone c-botao--compacto" aria-label="Sair da prova" onClick=${sair}><span class="c-ic">${IconeSvg('close')}</span></button>
      </header>
      ${erro ? html`<p class="c-erro tw-aviso" role="alert">${erro}</p>` : null}
      <div class="tw-rola">
        <div class="tw-prova-operador">
          <nav class="tw-numeros" aria-label="Questões">
            ${questoes.map((_, i) => html`
              <button key=${i} type="button" class=${respostas[i] !== null ? 'is-respondida' : ''} aria-current=${i === atual ? 'step' : null} aria-label=${`Questão ${i + 1}${respostas[i] !== null ? ', respondida' : ''}`} onClick=${() => setAtual(i)}>${i + 1}</button>`)}
          </nav>
          <fieldset class="tw-pergunta">
            <legend>${questao.enunciado}</legend>
            ${questao.alternativas.map((texto, a) => html`
              <label key=${`${atual}-${a}`} class=${`tw-opcao ${respostas[atual] === a ? 'is-marcada' : ''}`}>
                <input type="radio" name=${`q${atual}`} checked=${respostas[atual] === a} onChange=${() => marcar(a)} />
                <span>${texto}</span>
              </label>`)}
          </fieldset>
          <div class="tw-linha tw-passos">
            <button type="button" class="c-botao c-botao--secundario" disabled=${atual === 0} onClick=${() => setAtual(atual - 1)}><span class="c-ic">${IconeSvg('arrow_back')}</span> Anterior</button>
            ${ultima
              ? html`<button type="button" class="c-botao c-botao--principal" onClick=${() => encerrar()}><span class="c-ic">${IconeSvg('check')}</span> Enviar prova</button>`
              : html`<button type="button" class="c-botao c-botao--principal" onClick=${() => setAtual(atual + 1)}>Próxima <span class="c-ic">${IconeSvg('arrow_forward')}</span></button>`}
          </div>
        </div>
      </div>
    </div>`;
}

// Enquanto houver 2ª prova possível, o servidor não envia as respostas corretas.
function Resultado({ item, onVoltar }) {
  const aguardaSegunda = !item.gabarito_liberado;
  return html`
    <section class=${`c-cartao tw-resultado ${corTreinamento(item.id_trilha)}`}>
      <div class="tw-barra"></div>
      <div class="tw-resumo-grade">
        <span class=${`tw-nota ${item.nota < item.minima ? 'tw-falha' : 'tw-ok'}`}>${numero(item.nota)}</span>
        <div>
          <h2>${item.modulo}</h2>
          <span class="c-ajuda">${item.treinamento}</span>
          <div>Mínima ${numero(item.minima)} · ${situacao(item.nota, item.minima)}</div>
        </div>
        <button type="button" class="c-botao c-botao--secundario" onClick=${onVoltar}>Voltar</button>
      </div>
      ${aguardaSegunda ? html`<p class="tw-nota-aviso">Você ainda pode ter uma 2ª prova. As respostas corretas aparecem quando não houver mais tentativa.</p>` : null}
      <table class="c-tabela c-tabela--compacta">
        <thead><tr><th>Questão</th><th>Sua resposta</th>${aguardaSegunda ? null : html`<th>Resposta correta</th>`}<th>Resultado</th></tr></thead>
        <tbody>
          ${item.questoes.map((q, i) => html`
            <tr key=${i}>
              <td>${i + 1}. ${q.enunciado}</td>
              <td>${q.alternativas[q.resposta] || 'Sem resposta'}</td>
              ${aguardaSegunda ? null : html`<td>${q.alternativas[q.correta]}</td>`}
              <td>${q.acertou ? html`<strong class="tw-ok">Acertou</strong>` : html`<strong class="tw-falha">Errou</strong>`}</td>
            </tr>`)}
        </tbody>
      </table>
    </section>`;
}

// `ocultarVazio`: para quem não é Operador, as seções só aparecem se houver prova ou módulo próprio.
export function MinhasProvas({ ocultarVazio = false }) {
  const [dados, setDados] = useState(null);
  const [fazendo, setFazendo] = useState(null);
  const [resultado, setResultado] = useState(null);
  const [fechados, setFechados] = useState({});
  const [erro, setErro] = useState('');
  const [abrindo, setAbrindo] = useState(false);
  const carregar = () => listarMinhasProvas().then(setDados).catch((e) => setErro(e?.message || 'Não foi possível carregar suas provas.'));
  useEffect(() => { carregar(); }, []);
  const telaCheia = () => { document.documentElement.requestFullscreen?.().catch(() => {}); };
  const sairTelaCheia = () => { if (document.fullscreenElement) document.exitFullscreen().catch(() => {}); };
  const verResultado = (p) => lerMinhaProva(p.id_item, p.id_onboarding).then(setResultado).catch((e) => setErro(e?.message || 'Não foi possível abrir o resultado.'));
  const fazer = async (p) => {
    telaCheia();
    setAbrindo(true);
    setErro('');
    try {
      setFazendo(await iniciarProva(p.id_item, p.id_onboarding));
    } catch (e) {
      sairTelaCheia();
      setErro(e?.message || 'Não foi possível abrir a prova.');
      carregar();
    }
    setAbrindo(false);
  };
  const terminar = async (saida) => {
    const prova = fazendo;
    sairTelaCheia();
    setFazendo(null);
    await carregar();
    if (!saida) verResultado(prova);
  };
  if (resultado) return html`<${Resultado} item=${resultado} onVoltar=${() => setResultado(null)} />`;
  const abertas = dados?.abertas || [];
  const grupos = new Map();
  (dados?.realizados || []).forEach((m) => grupos.set(m.id_trilha, [...(grupos.get(m.id_trilha) || []), m]));
  if (ocultarVazio && !abertas.length && !grupos.size) return null;
  const marca = (trilha) => html`<span class=${`tw-marca ${corTreinamento(trilha)}`}></span>`;
  const vazio = (texto) => html`<tr><td colspan="5" class="c-ajuda">${dados ? texto : 'Carregando…'}</td></tr>`;

  return html`
    ${erro ? html`<p class="c-erro tw-aviso" role="alert">${erro}</p>` : null}
    <h2 class="tw-titulo">Provas abertas</h2>
    <section class="c-cartao tw-operador-tabela">
      <table class="c-tabela c-tabela--compacta">
        <thead><tr><th>Treinamento</th><th>Módulo</th><th>Tentativa</th><th>Tempo</th><th>Prova</th></tr></thead>
        <tbody>
          ${!abertas.length ? vazio('Nenhuma prova aberta.') : abertas.map((p) => html`
            <tr key=${chaveDe(p)}>
              <td>${marca(p.id_trilha)}${p.treinamento}</td>
              <td>${p.modulo}</td>
              <td>${p.tentativa}ª</td>
              <td>${p.tempo} min</td>
              <td>${p.agendada
                ? `Agendada para ${dataHora(p.agendada)}`
                : html`<button type="button" class="c-botao c-botao--principal c-botao--compacto" disabled=${abrindo} onClick=${() => fazer(p)}>Fazer prova</button>`}</td>
            </tr>`)}
        </tbody>
      </table>
    </section>

    <h2 class="tw-titulo">Treinamentos realizados</h2>
    <section class="c-cartao tw-operador-tabela">
      <table class="c-tabela c-tabela--compacta">
        <thead><tr><th>Módulo</th><th>Data</th><th>Nota / Mínima</th><th>Situação</th><th>Ações</th></tr></thead>
        <tbody>
          ${!grupos.size ? vazio('Nenhum treinamento realizado.') : [...grupos].map(([trilha, modulos]) => html`
            <tr key=${trilha} class="tw-grupo">
              <td colspan="5"><button type="button" aria-expanded=${String(!fechados[trilha])} onClick=${() => setFechados({ ...fechados, [trilha]: !fechados[trilha] })}>
                <span class="c-ic">${IconeSvg(fechados[trilha] ? 'chevron_right' : 'expand_more')}</span>
                ${marca(trilha)}<strong>${modulos[0].treinamento}</strong> <span>${modulos.length} ${modulos.length === 1 ? 'módulo' : 'módulos'}</span>
              </button></td>
            </tr>
            ${fechados[trilha] ? null : modulos.map((m) => html`
              <tr key=${chaveDe(m)}>
                <td>${m.modulo}</td>
                <td>${dataBr(m.data)}</td>
                <td>${m.nota === null ? '-' : html`<strong class=${m.nota < m.minima ? 'tw-falha' : ''}>${numero(m.nota)}</strong> / ${numero(m.minima)}`}</td>
                <td>${m.nota === null ? 'Realizado' : situacao(m.nota, m.minima)}</td>
                <td>${m.nota === null ? null : html`<button type="button" class="c-botao c-botao--secundario c-botao--compacto" onClick=${() => verResultado(m)}>Ver resultado</button>`}</td>
              </tr>`)}`)}
        </tbody>
      </table>
    </section>

    ${fazendo ? html`<${Prova} key=${fazendo.id_tentativa} prova=${fazendo} onFim=${terminar} />` : null}`;
}

// -- Resultados (Qualidade / Supervisor) -----------------------------------
const FAIXAS = { baixa: [0, 5], media: [5, 7], alta: [7, 10.01] };
const textoSegunda = (r) => ({ liberada: 'Liberada', feita: 'Realizada', em_andamento: 'Em andamento' }[r.segunda]
  || (r.segunda === 'agendada' ? `Agendada para ${dataHora(r.segunda_em)}` : ''));

function Individual({ item, onFechar }) {
  const [dados, setDados] = useState(null);
  const [numeroTentativa, setNumeroTentativa] = useState(null);
  const [erro, setErro] = useState('');
  useEffect(() => {
    let ativo = true;
    setDados(null);
    setNumeroTentativa(null);
    setErro('');
    lerResultadoProva(item.id_item, item.id_onboarding)
      .then((resposta) => ativo && setDados(resposta))
      .catch((e) => ativo && setErro(e?.message || 'Não foi possível abrir o resultado.'));
    return () => { ativo = false; };
  }, [item.id_item, item.id_onboarding]);
  const tentativas = dados?.tentativas || [];
  const tentativa = tentativas.find((t) => t.numero === numeroTentativa) || [...tentativas].sort((a, b) => b.nota - a.nota)[0];
  return html`
    <aside class=${`c-painel-lateral tw-individual ${corTreinamento(item.id_trilha)}`} role="dialog" aria-label=${`Resultado de ${item.operador}`}>
      <div class="tw-barra"></div>
      <div class="tw-janela-topo">
        <h3>${item.operador}</h3>
        <button type="button" class="c-botao c-botao--texto c-botao--icone c-botao--compacto" aria-label="Fechar" onClick=${onFechar}><span class="c-ic">${IconeSvg('close')}</span></button>
      </div>
      <div class="tw-individual-resumo">
        <span class="c-ajuda">${item.treinamento} · ${item.modulo}</span>
        <div>Nota <strong>${numero(item.nota)}</strong> · Mínima ${numero(item.minima)} · ${situacao(item.nota, item.minima)}</div>
      </div>
      ${tentativas.length > 1 ? html`<div class="c-abas" role="tablist" aria-label="Tentativas">
        ${tentativas.map((t) => html`<button key=${t.numero} type="button" role="tab" class="c-aba" aria-selected=${String(tentativa.numero === t.numero)} onClick=${() => setNumeroTentativa(t.numero)}>${t.numero}ª prova · ${numero(t.nota)}</button>`)}
      </div>` : null}
      ${erro ? html`<p class="c-erro tw-aviso" role="alert">${erro}</p>` : null}
      <ol class="tw-rola tw-respostas">
        ${(tentativa?.questoes || []).map((q, i) => html`
          <li key=${i}>
            <strong>${i + 1}. ${q.enunciado}</strong>
            <div>Respondeu: ${q.alternativas[q.resposta] || 'Sem resposta'}</div>
            ${q.correta === undefined ? null : html`<div>Correta: ${q.alternativas[q.correta]}</div>`}
            <div><strong class=${q.acertou ? 'tw-ok' : 'tw-falha'}>${q.acertou ? 'Acertou' : 'Errou'}</strong> · ${q.acertou ? q.pontos : 0} de ${plural(q.pontos)}</div>
          </li>`)}
      </ol>
    </aside>`;
}

// Resumo do treinamento: todos os módulos com chamada; média final = média simples dos módulos feitos, valendo a maior nota.
const notaCor = (valor, minima) => (valor === null ? html`<span class="c-ajuda">-</span>` : html`<span class=${valor < minima ? 'tw-falha' : ''}>${numero(valor)}</span>`);

function montarResumo(registros) {
  const modulos = new Map();
  const pessoas = new Map();
  registros.forEach((r) => {
    const m = modulos.get(r.id_item) || { id: r.id_item, nome: r.modulo, minima: null, total: 0 };
    if (r.tem_prova) { m.minima = r.minima; m.total = Math.max(m.total, r.total); }
    modulos.set(r.id_item, m);
    const p = pessoas.get(r.pessoa) || { pessoa: r.pessoa, operador: r.operador, feitas: new Map() };
    if (r.nota !== null && !(p.feitas.get(r.id_item)?.nota >= r.nota)) p.feitas.set(r.id_item, r);
    pessoas.set(r.pessoa, p);
  });
  const colunas = [...modulos.values()].sort((a, b) => a.id - b.id);
  const total = colunas.reduce((s, m) => s + m.total, 0);
  const linhas = [...pessoas.values()].map((p) => {
    const feitas = [...p.feitas.values()];
    return {
      pessoa: p.pessoa,
      operador: p.operador,
      notas: colunas.map((m) => (p.feitas.has(m.id) ? p.feitas.get(m.id).nota : null)),
      pontos: feitas.length ? feitas.reduce((s, r) => s + r.pontos, 0) : null,
      media: feitas.length ? media(feitas.map((r) => r.nota)) : null,
      minima: feitas.length ? media(feitas.map((r) => r.minima)) : null,
    };
  });
  const comProva = colunas.filter((m) => m.minima !== null);
  return { colunas, linhas, total, minima: comProva.length ? media(comProva.map((m) => m.minima)) : null };
}

function ResumoTreinamento({ registros }) {
  const [ordem, setOrdem] = useState({ coluna: 'media', sentido: 'descending' });
  const resumo = montarResumo(registros);
  const comNota = resumo.linhas.filter((l) => l.media !== null).sort((a, b) => b.media - a.media);
  const naMedia = comNota.filter((l) => l.media >= l.minima).length;
  const comEmpates = (lista) => lista.filter((l, i) => i < 3 || numero(l.media) === numero(lista[2].media));
  const valor = (l, coluna) => (coluna === 'operador' ? l.operador : coluna === 'media' ? l.media : coluna === 'pontos' ? l.pontos : l.notas[coluna]);
  const linhas = [...resumo.linhas].sort((a, b) => {
    const [x, y] = [valor(a, ordem.coluna), valor(b, ordem.coluna)];
    if (x === null || y === null) return x === null ? 1 : -1; // sem prova sempre no fim
    const d = typeof x === 'string' ? x.localeCompare(y, 'pt-BR') : x - y;
    return ordem.sentido === 'ascending' ? d : -d;
  });
  const cabecalho = (coluna, rotulo, classe = 'tw-valor') => html`
    <th key=${coluna} class=${classe} aria-sort=${ordem.coluna === coluna ? ordem.sentido : null}>
      <button type="button" class="c-ordenar" onClick=${() => setOrdem({ coluna, sentido: ordem.coluna === coluna && ordem.sentido === 'descending' ? 'ascending' : 'descending' })}>
        ${rotulo}${ordem.coluna === coluna ? html`<span class="c-ic">${IconeSvg(ordem.sentido === 'ascending' ? 'arrow_upward' : 'arrow_downward')}</span>` : null}
      </button>
    </th>`;
  const indicador = (rotulo, conteudo, ajuda) => html`
    <div class="c-indicador"><span class="c-ind-rotulo">${rotulo}</span><span class="c-ind-valor">${conteudo}</span><span class="c-ind-nota">${ajuda}</span></div>`;
  const destaque = (titulo, lista) => html`
    <section class="c-cartao tw-destaque">
      <h3 class="tw-titulo">${titulo}</h3>
      <ol>${lista.map((l) => html`<li key=${l.pessoa}><span>${l.operador}</span><strong>${notaCor(l.media, l.minima)}</strong></li>`)}</ol>
    </section>`;

  return html`
    <div class="tw-resumo-grade">
    <div class="tw-resumo-lado">
    <div class="c-indicadores tw-indicadores">
      ${indicador('Média da turma', notaCor(comNota.length ? media(comNota.map((l) => l.media)) : null, resumo.minima), resumo.minima === null ? 'sem prova' : `mínima ${numero(resumo.minima)}`)}
      ${indicador('Maior média', notaCor(comNota[0]?.media ?? null, comNota[0]?.minima), comNota[0]?.operador || '-')}
      ${indicador('Menor média', notaCor(comNota[comNota.length - 1]?.media ?? null, comNota[comNota.length - 1]?.minima), comNota[comNota.length - 1]?.operador || '-')}
      ${indicador('Na média / abaixo', `${naMedia} / ${comNota.length - naMedia}`, `${comNota.length} com prova`)}
      ${indicador('Sem prova', resumo.linhas.length - comNota.length, `de ${resumo.linhas.length} participantes`)}
    </div>
    <div class="tw-destaques">
      ${destaque('Melhores notas', comEmpates(comNota))}
      ${destaque('Menores notas', comEmpates([...comNota].reverse()))}
    </div>
    </div>
    <section class="c-cartao tw-tabela-resumo">
      <table class="c-tabela c-tabela--compacta" style=${{ '--linhas': linhas.length }}>
        <thead><tr>
          ${cabecalho('operador', 'Operador', '')}
          ${resumo.colunas.map((m, i) => cabecalho(i, m.nome))}
          ${cabecalho('pontos', 'Pontos')}
          ${cabecalho('media', 'Média final')}
        </tr></thead>
        <tbody>
          ${linhas.map((l) => html`
            <tr key=${l.pessoa}>
              <td>${l.operador}</td>
              ${l.notas.map((n, i) => html`<td key=${i} class="tw-valor">${notaCor(n, resumo.colunas[i].minima)}</td>`)}
              <td class="tw-valor">${l.pontos === null ? '-' : `${l.pontos}/${resumo.total}`}</td>
              <td class="tw-valor"><strong>${notaCor(l.media, l.minima)}</strong></td>
            </tr>`)}
        </tbody>
      </table>
    </section>
    </div>`;
}

export function ResultadosProvas({ podeLiberar = false }) {
  const [aba, setAba] = useState('treinamento');
  const [filtros, setFiltros] = useState({ treinamento: '', modulo: '', faixa: '', situacao: '' });
  const [ordem, setOrdem] = useState('ascending');
  const [marcados, setMarcados] = useState([]);
  const [agendar, setAgendar] = useState(null);
  const [quando, setQuando] = useState('');
  const [fechados, setFechados] = useState({});
  const [aberto, setAberto] = useState(null);
  const [registros, setRegistros] = useState(null);
  const [trilha, setTrilha] = useState('');
  const [erro, setErro] = useState('');
  const [gravando, setGravando] = useState(false);
  const carregar = () => listarResultadosProvas().then(setRegistros).catch((e) => setErro(e?.message || 'Não foi possível carregar os resultados.'));
  useEffect(() => { carregar(); }, []);

  const todos = registros || [];
  const feitos = todos.filter((r) => r.nota !== null);
  const pendente = (r) => podeLiberar && r.pode_segunda && !r.segunda;
  const linhas = feitos.filter((r) => (!filtros.treinamento || r.treinamento === filtros.treinamento)
    && (!filtros.modulo || r.modulo === filtros.modulo)
    && (!filtros.faixa || (r.nota >= FAIXAS[filtros.faixa][0] && r.nota < FAIXAS[filtros.faixa][1]))
    && (!filtros.situacao || (r.nota >= r.minima ? 'aprovado' : 'abaixo') === filtros.situacao))
    .sort((a, b) => (ordem === 'ascending' ? a.nota - b.nota : b.nota - a.nota));
  const selecionados = linhas.filter((r) => marcados.includes(chaveDe(r)) && pendente(r)).map(chaveDe);
  const aplicar = async (chaves, disponivelEm = null) => {
    setGravando(true);
    setErro('');
    try {
      await liberarSegundaProva(todos.filter((r) => chaves.includes(chaveDe(r))).map((r) => ({ id_item: r.id_item, id_onboarding: r.id_onboarding })), disponivelEm);
      setMarcados([]);
      setAgendar(null);
      setQuando('');
    } catch (e) {
      setErro(e?.message || 'Não foi possível liberar a 2ª prova.');
    }
    await carregar();
    setGravando(false);
  };
  const trilhas = new Map();
  todos.forEach((r) => {
    const atual = trilhas.get(r.id_trilha);
    if (!atual || r.data > atual.data) trilhas.set(r.id_trilha, { nome: r.treinamento, data: r.data });
  });
  const trilhaAtual = trilhas.has(Number(trilha)) ? Number(trilha) : trilhas.keys().next().value;
  const filtro = (chave, rotulo, opcoes) => html`
    <select class="c-entrada c-entrada--compacta" aria-label=${rotulo} value=${filtros[chave]} onChange=${(e) => setFiltros({ ...filtros, [chave]: e.target.value })}>
      <option value="">${rotulo}</option>
      ${opcoes.map(([valor, texto]) => html`<option key=${valor} value=${valor}>${texto}</option>`)}
    </select>`;
  const unicos = (campo) => [...new Set(feitos.map((r) => r[campo]))].map((v) => [v, v]);

  const linha = (r) => html`
    <tr key=${chaveDe(r)}>
      <td><input type="checkbox" aria-label=${`Selecionar ${r.operador}`} disabled=${!pendente(r)} checked=${selecionados.includes(chaveDe(r))} onChange=${(e) => setMarcados(e.target.checked ? [...marcados, chaveDe(r)] : marcados.filter((c) => c !== chaveDe(r)))} /></td>
      <td><button type="button" class="tw-nome" onClick=${() => setAberto(r)}>${r.operador}</button></td>
      <td><span class=${`tw-marca ${corTreinamento(r.id_trilha)}`}></span>${r.treinamento} <span class="c-ajuda">· ${r.modulo}</span></td>
      <td class="tw-valor"><strong class=${r.nota < r.minima ? 'tw-falha' : ''}>${numero(r.nota)}</strong></td>
      <td class="tw-valor">${numero(r.minima)}</td>
      <td>${situacao(r.nota, r.minima)}</td>
      <td>${pendente(r)
        ? html`<button type="button" class="c-botao c-botao--secundario c-botao--compacto" disabled=${gravando} onClick=${() => aplicar([chaveDe(r)])}>Liberar</button>
               <button type="button" class="c-botao c-botao--texto c-botao--compacto" onClick=${() => setAgendar([chaveDe(r)])}>Agendar</button>`
        : textoSegunda(r) || html`<span class="c-ajuda">-</span>`}</td>
    </tr>`;

  const grupos = [...new Map(linhas.map((r) => [r.pessoa, r.operador]))].sort((a, b) => a[1].localeCompare(b[1], 'pt-BR'));

  return html`
    <div class="c-abas" role="tablist" aria-label="Agrupar resultados">
      ${[['treinamento', 'Por treinamento'], ['operador', 'Por operador'], ['resumo', 'Resumo do treinamento']].map(([chave, rotulo]) => html`
        <button key=${chave} type="button" role="tab" class="c-aba" aria-selected=${String(aba === chave)} onClick=${() => setAba(chave)}>${rotulo}</button>`)}
    </div>
    ${erro ? html`<p class="c-erro tw-aviso" role="alert">${erro}</p>` : null}
    ${aba === 'resumo' ? (trilhaAtual === undefined ? html`<p class="c-ajuda">${registros ? 'Nenhum treinamento com chamada.' : 'Carregando…'}</p>` : html`
      <div class="tw-filtros">
        <select class="c-entrada c-entrada--compacta" aria-label="Treinamento" value=${String(trilhaAtual)} onChange=${(e) => setTrilha(e.target.value)}>
          ${[...trilhas].map(([id, t]) => html`<option key=${id} value=${String(id)}>${t.nome} · última chamada em ${dataBr(t.data)}</option>`)}
        </select>
      </div>
      <${ResumoTreinamento} key=${trilhaAtual} registros=${todos.filter((r) => r.id_trilha === trilhaAtual)} />`) : html`
    <div class="tw-filtros">
      ${filtro('treinamento', 'Todos os treinamentos', unicos('treinamento'))}
      ${filtro('modulo', 'Todos os módulos', unicos('modulo'))}
      ${filtro('faixa', 'Todas as notas', [['baixa', 'Menor que 5'], ['media', 'De 5 a 6,9'], ['alta', '7 ou mais']])}
      ${filtro('situacao', 'Todas as situações', [['aprovado', 'Aprovado'], ['abaixo', 'Abaixo da mínima']])}
    </div>
    ${selecionados.length || agendar ? html`
      <div class="tw-lote">
        <strong>${agendar ? agendar.length : selecionados.length} selecionado(s)</strong>
        <button type="button" class="c-botao c-botao--principal c-botao--compacto" disabled=${!!agendar || gravando} onClick=${() => aplicar(selecionados)}>Liberar 2ª prova</button>
        <button type="button" class="c-botao c-botao--secundario c-botao--compacto" aria-expanded=${String(!!agendar)} onClick=${() => setAgendar(selecionados)}>Agendar</button>
        ${agendar ? html`
          <div class="tw-agendar" role="group" aria-label="Agendar 2ª prova">
            <input class="c-entrada c-entrada--compacta" type="datetime-local" aria-label="Data e hora" value=${quando} onInput=${(e) => setQuando(e.target.value)} />
            <button type="button" class="c-botao c-botao--principal c-botao--compacto" disabled=${!quando || gravando} onClick=${() => aplicar(agendar, quando)}>Confirmar</button>
            <button type="button" class="c-botao c-botao--texto c-botao--compacto" onClick=${() => setAgendar(null)}>Cancelar</button>
          </div>` : null}
      </div>` : null}
    <section class="c-cartao tw-tabela-resultados">
      <table class="c-tabela c-tabela--compacta">
        <thead><tr>
          <th aria-label="Seleção"></th><th>Operador</th><th>Treinamento / Módulo</th>
          <th class="tw-valor" aria-sort=${ordem}><button type="button" class="c-ordenar" onClick=${() => setOrdem(ordem === 'ascending' ? 'descending' : 'ascending')}>Nota <span class="c-ic">${IconeSvg(ordem === 'ascending' ? 'arrow_upward' : 'arrow_downward')}</span></button></th>
          <th class="tw-valor">Mínima</th><th>Situação</th><th>2ª prova</th>
        </tr></thead>
        <tbody>
          ${!linhas.length ? html`<tr><td colspan="7" class="c-ajuda">${!registros ? 'Carregando…' : feitos.length ? 'Nenhum resultado para os filtros.' : 'Nenhuma prova realizada.'}</td></tr>`
            : aba === 'treinamento' ? linhas.map(linha)
              : grupos.map(([pessoa, nome]) => {
                const itens = linhas.filter((r) => r.pessoa === pessoa);
                return html`
                <tr key=${pessoa} class="tw-grupo">
                  <td colspan="7"><button type="button" aria-expanded=${String(!fechados[pessoa])} onClick=${() => setFechados({ ...fechados, [pessoa]: !fechados[pessoa] })}>
                    <span class="c-ic">${IconeSvg(fechados[pessoa] ? 'chevron_right' : 'expand_more')}</span>
                    <strong>${nome}</strong> <span>Média ${numero(media(itens.map((r) => r.nota)))} · ${itens.length} ${itens.length === 1 ? 'prova' : 'provas'}</span>
                  </button></td>
                </tr>
                ${fechados[pessoa] ? null : itens.map(linha)}`;
              })}
        </tbody>
      </table>
    </section>`}
    ${aberto ? html`<${Individual} item=${aberto} onFechar=${() => setAberto(null)} />` : null}`;
}

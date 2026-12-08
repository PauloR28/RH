import { html, useEffect, useRef, useState } from '../../infraestrutura-react.js';
import { Esqueleto, Estado, Ic } from '../../ui/components/ds.js?v=20261208-treinamento-provas';
import { buscarMensagensChat } from '../../services/api/chat.js?v=20261208-treinamento-provas';

// Resultados da busca de mensagens (Quadro 6 da amostra v8, aprovado em 14/11/2026). Ocupa o lugar da conversa enquanto
// há termo; o servidor só devolve o que a pessoa vê. O termo destacado é montado aqui com as posições do servidor:
// o texto entra como texto (o htm escapa), nunca como HTML.

const PERTO_DO_FIM_PX = 160;
// Busca olha os últimos 30 dias; "Buscar mais antigas" amplia: 30 -> 90 -> 365 -> tudo (0).
const PROXIMO_PERIODO = { 30: 90, 90: 365, 365: 0 };
const ROTULO_PERIODO = { 30: 'últimos 30 dias', 90: 'últimos 90 dias', 365: 'último ano', 0: 'todo o período' };

function quando(iso) {
  if (!iso) return '';
  const data = new Date(iso);
  const hoje = new Date();
  const ontem = new Date();
  ontem.setDate(hoje.getDate() - 1);
  const hora = data.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' });
  if (data.toDateString() === hoje.toDateString()) return `hoje ${hora}`;
  if (data.toDateString() === ontem.toDateString()) return `ontem ${hora}`;
  return data.toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit', ...(data.getFullYear() !== hoje.getFullYear() ? { year: 'numeric' } : {}) });
}

const iniciais = (nome) => {
  const partes = String(nome || '').split(' ').filter(Boolean);
  if (!partes.length) return '?';
  return (partes.length === 1 ? partes[0].slice(0, 2) : partes[0][0] + partes[partes.length - 1][0]).toUpperCase();
};

/** Trecho com o termo dentro de <mark class="c-chat-achado">, a partir das posições [início, fim) do servidor. */
export function trechoMarcado(trecho, destaques = []) {
  const partes = [];
  let pos = 0;
  [...destaques].sort((a, b) => a[0] - b[0]).forEach(([inicio, fim], i) => {
    if (inicio < pos || fim > trecho.length || inicio >= fim) return;
    if (inicio > pos) partes.push(trecho.slice(pos, inicio));
    partes.push(html`<mark key=${`m${i}`} class="c-chat-achado">${trecho.slice(inicio, fim)}</mark>`);
    pos = fim;
  });
  if (pos < trecho.length) partes.push(trecho.slice(pos));
  return partes;
}

const ICONE = { conversa: 'chat-text', comunicados: 'megaphone', direta: 'user' };

export function ResultadosBusca({ termo, aoFechar, aoIr }) {
  const [resultados, setResultados] = useState([]);
  const [proximo, setProximo] = useState(null);
  const [carregando, setCarregando] = useState(true);
  const [carregandoMais, setCarregandoMais] = useState(false);
  const [erro, setErro] = useState('');
  const [dias, setDias] = useState(30);
  const lista = useRef(null);
  const pedido = useRef(0);

  useEffect(() => { setDias(30); }, [termo]);

  useEffect(() => {
    const meu = ++pedido.current;
    setCarregando(true);
    setErro('');
    buscarMensagensChat(termo, null, null, dias)
      .then((r) => {
        if (meu !== pedido.current) return; // chegou a resposta de um termo antigo
        setResultados(r.resultados || []);
        setProximo(r.proximo || null);
      })
      .catch((e) => { if (meu === pedido.current) setErro(e?.message || 'Não foi possível buscar.'); })
      .finally(() => { if (meu === pedido.current) setCarregando(false); });
  }, [termo, dias]);

  // Rolou até o fim e há mais páginas: carrega as próximas 20.
  const aoRolar = async () => {
    const caixa = lista.current;
    if (!caixa || !proximo || carregandoMais) return;
    if (caixa.scrollHeight - caixa.scrollTop - caixa.clientHeight > PERTO_DO_FIM_PX) return;
    setCarregandoMais(true);
    try {
      const r = await buscarMensagensChat(termo, proximo, null, dias);
      setResultados((atuais) => [...atuais, ...(r.resultados || [])]);
      setProximo(r.proximo || null);
    } catch (e) {
      setErro(e?.message || 'Não foi possível carregar mais resultados.');
    } finally {
      setCarregandoMais(false);
    }
  };

  const quantos = resultados.length;
  const maisAntigas = dias in PROXIMO_PERIODO
    ? html`<button type="button" class="c-botao c-botao--texto c-botao--compacto" onClick=${() => setDias(PROXIMO_PERIODO[dias])}>Buscar mais antigas</button>`
    : null;
  return html`<section class="c-chat-centro" aria-label=${`Resultados da busca por ${termo}`}>
    <div class="c-chat-cab">
      <${Ic} nome="magnifying-glass" className="c-ic--20" />
      <h1>Resultados para "${termo}"</h1>
      <span class="c-ajuda">${carregando ? 'Buscando…' : `${quantos}${proximo ? '+' : ''} ${quantos === 1 ? 'mensagem' : 'mensagens'} · ${ROTULO_PERIODO[dias]}`}</span>
      <button type="button" class="c-botao c-botao--texto c-botao--icone c-botao--compacto c-chat-cab-cfg" aria-label="Fechar busca" title="Fechar busca"
        onClick=${aoFechar}><${Ic} nome="x" /></button>
    </div>
    ${carregando
      ? html`<div class="c-chat-lista"><${Esqueleto} linhas=${5} /></div>`
      : !quantos && !erro
        ? html`<div class="c-chat-lista"><${Estado} icone="magnifying-glass" titulo="Nenhuma mensagem encontrada" rotuloAcao=${dias in PROXIMO_PERIODO ? 'Buscar mais antigas' : ''} aoAcao=${() => setDias(PROXIMO_PERIODO[dias])} texto=${`Tente outra palavra. A busca olha ${ROTULO_PERIODO[dias]}.`} /></div>`
        : html`<div class="c-chat-lista" ref=${lista} onScroll=${aoRolar}>
            ${resultados.map((r) => html`<article key=${r.id} class="c-chat-res">
              <div class="c-chat-res-onde">
                <${Ic} nome=${ICONE[r.canal.tipo] || 'chat-text'} />
                <span>${r.canal.tipo === 'direta' ? `${r.canal.nome} (conversa direta)` : r.canal.nome}</span>
                <span class="c-chat-hora">${quando(r.criado_em)}</span>
              </div>
              <div class="c-chat-res-corpo">
                <span class="c-avatar" aria-hidden="true">${iniciais(r.autor)}</span>
                <div>
                  <div class="c-chat-meta">
                    <span class="c-chat-quem">${r.autor}</span>
                    ${r.cargo ? html`<span class="c-chat-cargo">${r.cargo}</span>` : null}
                    <span class="c-chat-meta-acoes">
                      <button type="button" class="c-botao c-botao--texto c-botao--compacto" onClick=${() => aoIr(r)}
                        aria-label=${`Ir para a mensagem de ${r.autor} em ${r.canal.nome}`}><${Ic} nome="arrow-right" />Ir para a mensagem</button>
                    </span>
                  </div>
                  <p class="c-chat-texto">${trechoMarcado(r.trecho, r.destaques)}</p>
                </div>
              </div>
            </article>`)}
            ${carregandoMais ? html`<${Esqueleto} linhas=${2} />` : null}
            ${!proximo && quantos ? html`<p class="c-ajuda c-chat-res-fim">Fim dos resultados. A busca olha só os canais e conversas que você vê.</p>` : null}
            ${!proximo && maisAntigas ? html`<div class="c-chat-res-fim">${maisAntigas}</div>` : null}
            ${erro ? html`<div class="c-faixa c-faixa--perigo" role="alert"><${Ic} nome="warning" /><div class="c-faixa-txt"><p>${erro}</p></div></div>` : null}
          </div>`}
  </section>`;
}

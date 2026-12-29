import { html, useEffect, useMemo, useState } from '../../infraestrutura-react.js';
import { PainelRh } from '../../ui/componentes-compartilhados.js';
import { Esqueleto, Estado, Ic, Selo } from '../../ui/components/ds.js?v=20261229-chat-diretas';
import { listarCanaisAdminChat, listarUnidadesAdminChat, obterRetencaoChat } from '../../services/api/chat.js?v=20261229-chat-diretas';
import { ConfigurarCanal } from './configurar.js?v=20261229-chat-diretas';
import { REGRAS_DM, RegraConversaDireta } from './diretas.js?v=20261229-chat-diretas';
import { AbaAparencia } from './aparencia.js?v=20261229-chat-diretas';
import { PrazoGuarda } from './retencao.js?v=20261229-chat-diretas';
import { AbaConversas, JanelaEncerrarCanal, JanelasConversas, useConversas } from './conversas.js?v=20261229-chat-diretas';

// Tecnologia > Chat (visual aprovado pelo Paulo em 30/11/2026): tudo o que configura o chat saiu das telas de conversa
// e veio para cá. Abas: Canais (tabela + Editar/Novo canal, Janela de configurar.js), Conversa direta (regra por Unidade,
// janela de diretas.js) e Prazo de guarda (retencao.js). Quem vê: chat.administrar (a tela pede essa permissão); o Prazo
// de guarda só para o Administrador. O servidor confere tudo de novo nas rotas /chat/admin/*.

const fmt = new Intl.NumberFormat('pt-BR');
const TIPOS = { conversa: 'Conversa', comunicados: 'Comunicados' };
const nomes = (lista) => (lista || []).map((p) => p.nome).join(', ');
const pessoasDoCanal = (canal, porPerfil) => {
  const perfis = canal.quem_ve ? canal.quem_ve.map((p) => p.id) : Object.keys(porPerfil || {});
  return perfis.reduce((t, p) => t + (Number(porPerfil?.[p]) || 0), 0);
};
const quando = (iso) => (iso ? new Date(iso).toLocaleString('pt-BR', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' }) : '');

function Erro({ texto }) {
  return html`<div class="c-faixa c-faixa--perigo" role="alert"><${Ic} nome="warning" /><div class="c-faixa-txt"><p>${texto}</p></div></div>`;
}

function AbaCanais({ unidades, linhas, erro, aoEditar, aoEncerrar }) {
  const [busca, setBusca] = useState('');
  const [unidade, setUnidade] = useState('');
  const [tipo, setTipo] = useState('');
  const [situacao, setSituacao] = useState('ativos'); // padrão: só os ativos; arquivados à parte
  const lista = useMemo(() => {
    const termo = busca.trim().toLowerCase();
    return (linhas || []).filter((c) => (!unidade || c.unidade === unidade) && (!tipo || c.tipo === tipo)
      && (situacao === 'todos' || (situacao === 'arquivados') === Boolean(c.arquivado))
      && (!termo || c.nome.toLowerCase().includes(termo)));
  }, [linhas, busca, unidade, tipo, situacao]);
  return html`<div class="c-chat-admin-aba">
    <div class="c-filtros">
      <label class="c-com-icone c-busca"><${Ic} nome="magnifying-glass" />
        <input class="c-entrada c-entrada--compacta" type="search" placeholder="Buscar canal" aria-label="Buscar canal" value=${busca}
          onInput=${(e) => setBusca(e.target.value)} /></label>
      <select class="c-entrada c-entrada--compacta" aria-label="Unidade" value=${unidade} onChange=${(e) => setUnidade(e.target.value)}>
        <option value="">Todas as Unidades</option>
        ${(unidades || []).map((u) => html`<option key=${u.chave} value=${u.chave}>${u.nome}</option>`)}
      </select>
      <select class="c-entrada c-entrada--compacta" aria-label="Tipo" value=${tipo} onChange=${(e) => setTipo(e.target.value)}>
        <option value="">Todos os tipos</option>
        ${Object.entries(TIPOS).map(([v, r]) => html`<option key=${v} value=${v}>${r}</option>`)}
      </select>
      <select class="c-entrada c-entrada--compacta" aria-label="Situação" value=${situacao} onChange=${(e) => setSituacao(e.target.value)}>
        <option value="ativos">Ativos</option>
        <option value="arquivados">Arquivados</option>
        <option value="todos">Ativos e arquivados</option>
      </select>
    </div>
    ${erro ? html`<${Erro} texto=${erro} />` : null}
    <div class="c-tabela-caixa">
    ${linhas === null && !erro
      ? html`<${Esqueleto} linhas=${4} />`
      : !lista.length
        ? html`<${Estado} icone="chat-circle" titulo=${linhas?.length ? 'Nenhum canal com esse filtro.' : 'Nenhum canal ainda.'} />`
        : html`<table class="c-tabela c-tabela--compacta">
            <thead><tr><th>Canal</th><th>Unidade</th><th>Tipo</th><th>Quem vê</th><th>Quem envia</th><th class="c-centro">Pessoas</th><th class="c-acoes"></th></tr></thead>
            <tbody>${lista.map((c) => html`<tr key=${c.id}>
              <td data-papel="titulo"><b>${c.nome}</b>${c.arquivado ? html` <${Selo} tom="neutro">Arquivado</${Selo}>` : null}</td>
              <td>${c.unidade_nome}</td>
              <td>${TIPOS[c.tipo] || c.tipo}${c.fechado ? html` <${Selo} tom="atencao">Encerrado</${Selo}>` : null}</td>
              <td>${c.quem_ve ? nomes(c.quem_ve) : 'Todos da Unidade'}</td>
              <td>${c.quem_envia ? nomes(c.quem_envia) : 'Todos'}</td>
              <td class="c-centro">${fmt.format(c.pessoas)}</td>
              <td class="c-acoes" data-papel="acoes"><button type="button" class="c-botao c-botao--texto c-botao--compacto" onClick=${() => aoEditar(c)}
                aria-label=${`Editar o canal ${c.nome} (${c.unidade_nome})`}>Editar</button>
                ${aoEncerrar && !c.arquivado
    ? html`<button type="button" class="c-botao c-botao--texto c-botao--compacto" onClick=${() => aoEncerrar(c)}
                  aria-label=${`${c.fechado ? 'Reabrir' : 'Encerrar'} o canal ${c.nome} (${c.unidade_nome})`}><${Ic} nome=${c.fechado ? 'lock-open' : 'lock'} />${c.fechado ? 'Reabrir' : 'Encerrar'}</button>` : null}</td>
            </tr>`)}</tbody>
          </table>`}
    </div>
  </div>`;
}

function AbaDiretas({ unidades, erro, aoEditar }) {
  const ligadas = (unidades || []).filter((u) => u.chat_ligado);
  const regra = (valor) => REGRAS_DM.find(([v]) => v === valor) || REGRAS_DM[0];
  return html`<div class="c-tabela-caixa">
    ${erro ? html`<${Erro} texto=${erro} />` : null}
    ${unidades === null && !erro
      ? html`<${Esqueleto} linhas=${3} />`
      : !ligadas.length
        ? html`<${Estado} icone="users" titulo="Nenhuma Unidade com o Chat ligado." texto="Quem administra liga a função Chat em Acessos." />`
        : html`<table class="c-tabela c-tabela--compacta">
            <thead><tr><th>Unidade</th><th>Quem pode conversar direto</th><th class="c-acoes"></th></tr></thead>
            <tbody>${ligadas.map((u) => {
              const [, titulo, ajuda] = regra(u.regra_dm);
              const escolhidos = u.regra_dm === 'especificas' ? (u.dm_pessoas?.length || 0) + (u.dm_perfis?.length || 0) : 0;
              return html`<tr key=${u.chave}>
                <td data-papel="titulo"><b>${u.nome}</b></td>
                <td><span title=${ajuda}>${titulo}</span>${escolhidos ? html` <span class="c-ajuda">· ${escolhidos} ${escolhidos === 1 ? 'escolhida' : 'escolhidas'}</span>` : null}</td>
                <td class="c-acoes" data-papel="acoes"><button type="button" class="c-botao c-botao--texto c-botao--compacto" onClick=${() => aoEditar(u.chave)}
                  aria-label=${`Editar a conversa direta de ${u.nome}`}>Editar</button></td>
              </tr>`;
            })}</tbody>
          </table>`}
  </div>`;
}

function AbaPrazo({ cfg, erro, aoAlterar }) {
  if (erro) return html`<${Erro} texto=${erro} />`;
  if (!cfg) return html`<${Esqueleto} linhas=${3} />`;
  const ultima = cfg.execucoes?.[0];
  return html`<section class="c-chat-admin-prazo">
    <p><b>Guardar as mensagens por ${cfg.retencao_meses} meses</b>${cfg.retencao_meses === cfg.padrao ? ' (padrão)' : ''}</p>
    <p class="c-ajuda">Mensagens mais antigas que o prazo são apagadas de vez, toda madrugada, com curtidas, edições e anexos. Antes, o texto das conversas vai para o backup.</p>
    ${ultima
      ? html`<p class="c-ajuda">${ultima.situacao === 'falha'
          ? `Última limpeza falhou em ${quando(ultima.executado_em)}. Ela tenta de novo na próxima madrugada.`
          : `Última limpeza: ${quando(ultima.executado_em)} · ${fmt.format(ultima.mensagens)} ${ultima.mensagens === 1 ? 'mensagem apagada' : 'mensagens apagadas'}.`}</p>`
      : null}
    <div><button type="button" class="c-botao c-botao--secundario c-botao--compacto" onClick=${aoAlterar}><${Ic} nome="pencil-simple" />Alterar prazo</button></div>
  </section>`;
}

export function TelaChatAdmin({ controlador }) {
  const ehAdministrador = controlador?.estado?.perfilUsuario === 'administrador';
  const podePrazo = ehAdministrador && Boolean(controlador?.possuiPermissao?.('chat.administrar'));
  const podeExportar = Boolean(controlador?.possuiPermissao?.('chat.exportar'));
  const podeModerar = Boolean(controlador?.possuiPermissao?.('chat.moderar'));
  const abas = [['canais', 'Canais'], ...(podeExportar || podeModerar ? [['conversas', 'Conversas']] : []), ['diretas', 'Conversa direta'], ['aparencia', 'Aparência'], ...(podePrazo ? [['prazo', 'Prazo de guarda']] : [])];
  const [aba, setAba] = useState('canais');
  const conversas = useConversas({ podeExportar, podeModerar, ativo: aba === 'conversas' });
  const [unidades, setUnidades] = useState(null);
  const [linhas, setLinhas] = useState(null);
  const [erro, setErro] = useState('');
  const [prazo, setPrazo] = useState(null);
  const [erroPrazo, setErroPrazo] = useState('');
  const [encerrando, setEncerrando] = useState(null);
  const [editando, setEditando] = useState(null); // { canal } | { canal: null } (novo)
  const [regraDe, setRegraDe] = useState(null); // chave da Unidade
  const [alterandoPrazo, setAlterandoPrazo] = useState(false);

  // Uma chamada para as Unidades + uma por Unidade para os canais (a rota de canais é por Unidade).
  const carregar = async () => {
    setErro('');
    try {
      const r = await listarUnidadesAdminChat();
      const lista = r.unidades || [];
      setUnidades(lista);
      const porUnidade = await Promise.all(lista.map((u) => listarCanaisAdminChat(u.chave)));
      setLinhas(porUnidade.flatMap((d) => (d.canais || []).map((c) => ({ ...c, pessoas: pessoasDoCanal(c, d.pessoas_por_perfil) }))));
    } catch (e) {
      setErro(e?.message || 'Não foi possível carregar os canais.');
      setLinhas((atual) => atual || []);
      setUnidades((atual) => atual || []);
    }
  };
  const carregarPrazo = () => obterRetencaoChat()
    .then((r) => { setPrazo(r); setErroPrazo(''); })
    .catch((e) => setErroPrazo(e?.message || 'Não foi possível carregar o prazo.'));
  useEffect(() => { carregar(); }, []);
  useEffect(() => { if (aba === 'prazo' && !prazo) carregarPrazo(); }, [aba]);

  const unidadeAtual = unidades?.[0]?.chave || '';
  const trocarAba = (id) => setAba(id);
  const aoTeclarAba = (evento, indice) => {
    if (evento.key !== 'ArrowRight' && evento.key !== 'ArrowLeft') return;
    evento.preventDefault();
    const proximo = (indice + (evento.key === 'ArrowRight' ? 1 : abas.length - 1)) % abas.length;
    setAba(abas[proximo][0]);
    requestAnimationFrame(() => document.getElementById(`c-chat-admin-aba-${abas[proximo][0]}`)?.focus());
  };

  return html`<${PainelRh} screenId="screen-tecnologia-chat" navAtiva="screen-tecnologia-chat" subtituloMarca="Tecnologia" placeholderBusca="Buscar"
    controlador=${controlador} buscaGlobal=${false}>
    <div class="c-pagina c-chat-admin">
      <div class="c-pagina-cab">
        <div><h1>Chat</h1><p>Canais, conversas, conversa direta e prazo de guarda das mensagens.</p></div>
        ${aba === 'canais'
          ? html`<button type="button" class="c-botao c-botao--principal" disabled=${!unidades?.length || null} onClick=${() => setEditando({ canal: null })}>
              <${Ic} nome="plus" />Novo canal</button>`
          : aba === 'conversas' && podeExportar
            ? html`<button type="button" class="c-botao c-botao--principal" disabled=${!conversas.dados || null} onClick=${() => conversas.setJanela({ tipo: 'exportar' })}>
                <${Ic} nome="download" />Exportar</button>`
            : null}
      </div>
      <div class="c-abas" role="tablist" aria-label="Configurações do Chat">
        ${abas.map(([id, rotulo], i) => html`<button key=${id} type="button" class="c-aba" role="tab" id=${`c-chat-admin-aba-${id}`}
            aria-selected=${aba === id ? 'true' : 'false'} aria-controls="c-chat-admin-painel" tabIndex=${aba === id ? '0' : '-1'}
            onClick=${() => trocarAba(id)} onKeyDown=${(e) => aoTeclarAba(e, i)}>
            ${rotulo}${id === 'canais' && linhas ? html` <span class="c-conta">${linhas.filter((c) => !c.arquivado).length}</span>` : null}</button>`)}
      </div>
      <div id="c-chat-admin-painel" role="tabpanel" aria-labelledby=${`c-chat-admin-aba-${aba}`}>
        ${aba === 'canais'
          ? html`<${AbaCanais} unidades=${unidades} linhas=${linhas} erro=${erro} aoEditar=${(canal) => setEditando({ canal })} aoEncerrar=${podeModerar ? setEncerrando : null} />`
          : aba === 'conversas'
            ? html`<${AbaConversas} c=${conversas} />`
          : aba === 'diretas'
            ? html`<${AbaDiretas} unidades=${unidades} erro=${erro} aoEditar=${setRegraDe} />`
            : aba === 'aparencia'
              ? html`<${AbaAparencia} unidades=${unidades} erro=${erro} aoSalvar=${carregar} />`
              : html`<${AbaPrazo} cfg=${prazo} erro=${erroPrazo} aoAlterar=${() => setAlterandoPrazo(true)} />`}
      </div>
    </div>
    <${JanelasConversas} c=${conversas} />
    ${encerrando ? html`<${JanelaEncerrarCanal} canal=${encerrando} aoFechar=${() => setEncerrando(null)} aoConcluir=${() => { setEncerrando(null); carregar(); conversas.carregar(); }} />` : null}
    ${editando
      ? html`<${ConfigurarCanal} canal=${editando.canal} unidadeInicial=${unidadeAtual} aoFechar=${() => setEditando(null)}
          aoSalvar=${() => { setEditando(null); carregar(); }} />`
      : null}
    ${regraDe
      ? html`<${RegraConversaDireta} unidadeInicial=${regraDe} aoFechar=${() => setRegraDe(null)}
          aoSalvar=${() => { setRegraDe(null); carregar(); }} />`
      : null}
    ${alterandoPrazo && prazo
      ? html`<${PrazoGuarda} inicial=${prazo} aoFechar=${() => setAlterandoPrazo(false)}
          aoSalvar=${() => { setAlterandoPrazo(false); carregarPrazo(); }} />`
      : null}
  </${PainelRh}>`;
}

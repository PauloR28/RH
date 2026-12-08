import { html, useEffect, useState } from '../../../infraestrutura-react.js?v=20261208-treinamento-provas';
import { Campo, Esqueleto, Estado, Faixa, Ic, Janela, MenuAcoes, Navegar, Selo } from '../../../ui/components/ds.js?v=20261208-treinamento-provas';
import {
  atribuirFeriasOperadorEquipe,
  exportarPresencaOperadorEquipe,
  lerResumoOperadorEquipe,
  listarSupervisoresDestinoEquipe,
  listarSupervisoresOperacaoEquipe,
  removerOperadorEquipe,
} from '../../../services/api/equipes.js?v=20261208-treinamento-provas';
import { registrarTurnoverWfm } from '../../../services/api/wfm.js?v=20261208-treinamento-provas';
import { listarEquipesAdmin, moverEquipe } from '../../../services/api/equipes-admin.js?v=20261208-treinamento-provas';
import { lerContextoMonitoria, transferirOperacaoUsuario } from '../../../services/api/monitoria.js?v=20261208-treinamento-provas';
import { baixarArquivo } from '../../../features/monitoria/comum.js?v=20261208-treinamento-provas';
import { CHAVE_FILTROS_RELATORIO, CHAVE_SELECAO_RELATORIO } from '../../../shared/relatorios-hub.js?v=20261208-treinamento-provas';

// Janela de resumo do operador (Equipes, etapa 7; amostra aprovada por Paulo). Todos os números vêm prontos do servidor
// (GET /equipes/operadores/{id}/resumo): aqui só o desenho e as ações que o servidor liberou em `acoes`.

const HIST_POR_PAGINA = 5;
const TOM_CATEGORIA = { PRESENTE: 'sucesso', FALTA: 'perigo', JUSTIFICADA: 'atencao', AUSENCIA_PLANEJADA: 'informacao' };
const dataBr = (iso) => { const m = String(iso || '').match(/^(\d{4})-(\d{2})-(\d{2})/); return m ? `${m[3]}/${m[2]}/${m[1]}` : '—'; };
const diaMes = (iso) => String(iso || '').slice(8, 10);
const horario = (turno) => (turno?.entrada && turno?.saida ? `${turno.entrada} às ${turno.saida}` : '');
const nota = (v) => (v === null || v === undefined ? '—' : Number(v).toLocaleString('pt-BR', { minimumFractionDigits: 1, maximumFractionDigits: 1 }));
const horasTxt = (h) => (h?.horas === undefined || h?.horas === null ? '0' : Number(h.horas).toLocaleString('pt-BR', { maximumFractionDigits: 1 }));
// Nome sem "(inativo)/(excluído)" no fim: é como o histórico de monitorias compara o operador.
const nomeLimpo = (n) => String(n || '').replace(/\s*\((?:inativo|bloqueado|exclu[ií]do)\)\s*$/i, '').trim();
const mensagem = (e, padrao) => e?.message || padrao;
const paraIso = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
const diasEntre = (ini, fim) => Math.round((new Date(`${fim}T00:00:00`) - new Date(`${ini}T00:00:00`)) / 86400000);

// "em 20 min" a partir da hora do servidor (gerado_em) e do HH:MM da próxima pausa; vazio se não for possível.
function emQuantoTempo(geradoEm, hhmm) {
  const m = String(hhmm || '').match(/^(\d{2}):(\d{2})$/);
  const agora = String(geradoEm || '').match(/T(\d{2}):(\d{2})/);
  if (!m || !agora) return '';
  const falta = (Number(m[1]) * 60 + Number(m[2])) - (Number(agora[1]) * 60 + Number(agora[2]));
  if (falta <= 0) return '';
  return falta < 60 ? `em ${falta} min` : `em ${Math.floor(falta / 60)} h ${String(falta % 60).padStart(2, '0')} min`;
}

function HistoricoTreinamentos({ treinos }) {
  const [pagina, setPagina] = useState(1);
  const paginas = Math.max(1, Math.ceil(treinos.length / HIST_POR_PAGINA));
  const de = (pagina - 1) * HIST_POR_PAGINA;
  const itens = treinos.slice(de, de + HIST_POR_PAGINA);
  if (!treinos.length) return html`<${Estado} titulo="Nenhuma prova realizada" />`;
  return html`<div class="c-tabela-caixa"><table class="c-tabela c-tabela--compacta">
    <thead><tr><th scope="col" class="c-estica">Treinamento</th><th scope="col">Módulo</th><th scope="col">Data</th><th scope="col">Nota</th><th scope="col">Situação</th></tr></thead>
    <tbody>${itens.map((t) => html`<tr key=${`${t.id_item}-${t.id_onboarding}`}>
      <td class="c-estica" data-papel="titulo">${t.treinamento}</td><td>${t.modulo}</td><td>${dataBr(t.data)}</td>
      <td><b class=${t.nota < t.minima ? 'tw-falha' : ''}>${nota(t.nota)}</b></td>
      <td>${t.nota < t.minima ? html`<span class="tw-falha">Abaixo da mínima</span>` : 'Aprovado'}</td></tr>`)}</tbody></table>
    <div class="c-tabela-rodape"><span>${de + 1}–${de + itens.length} de ${treinos.length}</span>
      <${Navegar} grupo="Páginas" rotulo=${`${pagina} / ${paginas}`} rotuloAnterior="Página anterior" rotuloProximo="Próxima página"
        aoAnterior=${() => pagina > 1 && setPagina(pagina - 1)} aoProximo=${() => pagina < paginas && setPagina(pagina + 1)} /></div></div>`;
}

function Indicadores({ r, aoAbrirHistorico }) {
  // Média simples dos módulos (maior nota de cada); vermelho quando fica abaixo da média das mínimas.
  const treinos = r.treinamentos;
  const mediaDe = (campo) => (treinos?.length ? treinos.reduce((s, t) => s + t[campo], 0) / treinos.length : null);
  const mediaTreinos = mediaDe('nota');
  const p = r.presenca || {};
  const mon = r.monitoria;
  const link = r.pode_ver_historico_monitoria && mon;
  const valorNota = link
    ? html`<button type="button" class="c-botao c-botao--texto c-ind-link" title="Abrir monitorias do operador" aria-label=${`Nota média ${nota(mon.nota_media)}. Abrir histórico de monitorias do operador`} onClick=${aoAbrirHistorico}>${nota(mon.nota_media)}</button>`
    : nota(mon?.nota_media);
  const notaTxt = !mon ? 'sem acesso' : mon.quantidade ? (link ? `${mon.quantidade} · ver histórico` : `${mon.quantidade} ${mon.quantidade === 1 ? 'monitoria' : 'monitorias'}`) : 'sem monitorias';
  const just = p.faltas_justificadas || 0;
  return html`<div class="c-indicadores c-eqo-ind">
    <div class="c-indicador"><span class="c-ind-rotulo">Presenças</span><span class="c-ind-valor">${p.presencas ?? 0}</span><span class="c-ind-nota">últimos ${p.periodo?.dias || 60} dias</span></div>
    <div class="c-indicador"><span class="c-ind-rotulo">Faltas</span><span class="c-ind-valor">${p.faltas ?? 0}</span><span class="c-ind-nota">${just ? `${just} ${just === 1 ? 'justificada' : 'justificadas'}` : 'nenhuma justificada'}</span></div>
    <div class="c-indicador"><span class="c-ind-rotulo">Trocas no mês</span><span class="c-ind-valor">${r.trocas_mes?.total ?? 0}</span><span class="c-ind-nota">${r.trocas_mes?.ano_mes ? new Date(`${r.trocas_mes.ano_mes}-01T00:00:00`).toLocaleDateString('pt-BR', { month: 'long' }) : ''}</span></div>
    <div class="c-indicador"><span class="c-ind-rotulo">Horas no mês</span><span class="c-ind-valor">${horasTxt(r.horas_mes)}<small>h</small></span><span class="c-ind-nota">pela presença</span></div>
    <div class="c-indicador"><span class="c-ind-rotulo">Nota da monitoria</span><span class="c-ind-valor">${valorNota}</span><span class="c-ind-nota">${notaTxt}</span></div>
    ${!treinos ? null : html`<div class="c-indicador"><span class="c-ind-rotulo">Nota em treinamentos</span><span class=${`c-ind-valor ${treinos.length && mediaTreinos < mediaDe('minima') ? 'tw-falha' : ''}`}>${nota(mediaTreinos)}</span><span class="c-ind-nota">${treinos.length} ${treinos.length === 1 ? 'módulo' : 'módulos'}</span></div>`}
  </div>`;
}

function BlocoHoje({ r }) {
  const h = r.hoje || {};
  const turno = r.turno_hoje || {};
  const pausas = h.pausas || [];
  const trabalha = turno.situacao === 'TRABALHO' && turno.entrada;
  let corpo;
  if (!trabalha) corpo = html`<span class="c-eqo-hoje-item">${turno.rotulo || 'Sem escala'} hoje</span>`;
  else if (h.turno_encerrado) corpo = html`<span class="c-eqo-hoje-item">Turno encerrado</span><span class="c-eqo-hoje-item"><${Ic} nome="door-open" />Saída <b>${turno.saida}</b></span>`;
  else corpo = html`${h.proxima_pausa
    ? html`<span class="c-eqo-hoje-item"><${Ic} nome="timer" />Próxima pausa <b>${h.proxima_pausa}</b> <small>${emQuantoTempo(r.gerado_em, h.proxima_pausa)}</small></span>`
    : html`<span class="c-eqo-hoje-item">Sem mais pausas hoje</span>`}
    ${h.proxima_saida ? html`<span class="c-eqo-hoje-item"><${Ic} nome="door-open" />Saída <b>${h.proxima_saida}</b></span>` : null}`;
  return html`<div class="c-eqo-hoje">
    <div class="c-eqo-hoje-linha"><span class="c-eqo-hoje-tit"><${Ic} nome="clock" />Hoje</span>${corpo}</div>
    ${trabalha && !h.turno_encerrado && pausas.length ? html`<div class="c-eqo-hoje-chips" role="list" aria-label="Pausas de hoje">${pausas.map((p) => html`<span key=${`${p.inicio}${p.tipo}`} role="listitem" class=${`c-selo ${p.inicio === h.proxima_pausa ? 'c-selo--informacao' : 'c-selo--neutro'}`}>${p.inicio} ${p.rotulo} · ${p.duracao_min} min</span>`)}</div>` : null}
  </div>`;
}

function ProximosDias({ dias }) {
  return html`<div class="c-tabela-caixa"><table class="c-tabela c-tabela--dias c-tabela--compacta c-semana c-eqo-semana">
    <thead><tr>${dias.map((d, i) => html`<th key=${d.data} scope="col" class=${`c-dia-sem c-centro ${i === 0 ? 'c-hoje' : ''}`}>${d.dia_semana} ${diaMes(d.data)}${i === 0 ? ' · hoje' : ''}</th>`)}</tr></thead>
    <tbody><tr>${dias.map((d, i) => html`<td key=${d.data} class=${`c-dia-sem c-centro c-eqo-dia ${i === 0 ? 'c-hoje' : ''}`}>
      ${d.situacao === 'TRABALHO' && d.entrada ? html`<span class="c-forte">${d.entrada}</span><br /><span class="c-secundario">${d.saida}</span>`
        : d.situacao === 'FERIAS' ? html`<${Selo} tom="informacao">Férias<//>`
          : d.situacao === 'FOLGA' || d.situacao === 'DSR' ? html`<span class="c-folga c-eqo-folga">${d.rotulo}</span>`
            : html`<span class="c-secundario">${d.rotulo}</span>`}</td>`)}</tr></tbody></table></div>`;
}

function HistoricoPresenca({ hist, aoPagina, carregando }) {
  if (!hist.total) return html`<${Estado} titulo="Sem registros de presença neste período." />`;
  const de = (hist.pagina - 1) * hist.limite + 1;
  const ate = Math.min(hist.pagina * hist.limite, hist.total);
  return html`<div class="c-tabela-caixa" aria-busy=${carregando ? 'true' : null}><table class="c-tabela c-tabela--compacta">
    <thead><tr><th scope="col">Data</th><th scope="col">Situação</th><th scope="col" class="c-estica">Observação</th></tr></thead>
    <tbody>${hist.itens.map((h) => html`<tr key=${h.data}>
      <td data-papel="titulo">${dataBr(h.data)} <span class="c-secundario">${h.dia_semana}</span></td>
      <td data-papel="info" data-prioridade="1" data-primeira><span class=${`c-sigla c-selo--${TOM_CATEGORIA[h.categoria] || 'neutro'}`}>${h.sigla}</span> ${h.rotulo}</td>
      <td class="c-estica c-secundario" data-papel="info" data-prioridade="2">${h.observacao || '—'}</td></tr>`)}</tbody></table>
    <div class="c-tabela-rodape"><span>${de}–${ate} de ${hist.total}</span>
      <${Navegar} grupo="Páginas" rotulo=${`${hist.pagina} / ${hist.paginas}`} rotuloAnterior="Página anterior" rotuloProximo="Próxima página"
        aoAnterior=${() => hist.pagina > 1 && aoPagina(hist.pagina - 1)} aoProximo=${() => hist.pagina < hist.paginas && aoPagina(hist.pagina + 1)} /></div></div>`;
}

function JanelaFerias({ operador, escala, aoFechar, aoConcluir }) {
  const hoje = paraIso(new Date());
  const [saida, setSaida] = useState('');
  const [volta, setVolta] = useState('');
  const [justificativa, setJustificativa] = useState('');
  const [salvando, setSalvando] = useState(false);
  const [erro, setErro] = useState('');
  const dias = saida && volta && volta > saida ? diasEntre(saida, volta) : 0;
  const confirmar = async (e) => {
    e?.preventDefault?.();
    if (!dias) { setErro('Informe a saída e uma volta depois da saída.'); return; }
    setSalvando(true); setErro('');
    try { await atribuirFeriasOperadorEquipe(operador.id_usuario, { saida, volta, operacao: escala?.chave || '', justificativa: justificativa.trim() }); await aoConcluir(`Férias atribuídas a ${operador.nome}.`); } catch (falha) { setErro(mensagem(falha, 'Não foi possível atribuir as férias.')); } finally { setSalvando(false); }
  };
  return html`<${Janela} titulo=${`Atribuir férias · ${operador.nome}`} tamanho="pequena" onClose=${() => { if (!salvando) aoFechar(); }}
    rodape=${html`<button type="button" class="c-botao c-botao--secundario" disabled=${salvando || null} onClick=${aoFechar}>Cancelar</button>
      <button type="button" class="c-botao c-botao--principal" aria-busy=${salvando ? 'true' : null} disabled=${salvando || !dias || null} onClick=${confirmar}>${salvando ? 'Atribuindo…' : 'Atribuir férias'}</button>`}>
    <div class="c-janela-corpo">
      <${Faixa} tom="informacao" icone="info">Reflete na escala e no Diário de bordo. Os dias viram “Férias” e saem da presença esperada.<//>
      <div class="c-eqo-duas">
        <${Campo} rotulo="Data de saída"><input class="c-entrada" type="date" min=${hoje} value=${saida} onInput=${(e) => setSaida(e.target.value)} /><//>
        <${Campo} rotulo="Data de volta"><input class="c-entrada" type="date" min=${saida || hoje} value=${volta} onInput=${(e) => setVolta(e.target.value)} /><//>
      </div>
      ${dias ? html`<p class="c-ajuda">${dias} ${dias === 1 ? 'dia corrido' : 'dias corridos'} · volta em ${dataBr(volta)}.</p>` : null}
      <${Campo} rotulo="Justificativa" opcional=${true} cheio=${true}><textarea class="c-entrada" rows="2" maxlength="300" value=${justificativa} onInput=${(e) => setJustificativa(e.target.value)}></textarea><//>
      ${erro ? html`<div class="c-faixa c-faixa--perigo" role="alert"><${Ic} nome="warning" /><div class="c-faixa-txt"><p>${erro}</p></div></div>` : null}
    </div><//>`;
}

// Mudar de equipe: quem administra equipes (equipes.mover) escolhe uma equipe e a escala é mantida; o supervisor escolhe o
// colega que recebe o operador (mesma rota de "Transferir" da lista). O servidor valida escopo e regras nos dois caminhos.
function JanelaMudarEquipe({ operador, controlador, aoFechar, aoConcluir }) {
  const admin = controlador.possuiPermissao('equipes.mover');
  const [opcoes, setOpcoes] = useState(null);
  const [destino, setDestino] = useState('');
  const [salvando, setSalvando] = useState(false);
  const [erro, setErro] = useState('');
  useEffect(() => {
    let ativo = true;
    const entrega = (lista) => ativo && setOpcoes(lista);
    if (admin) listarEquipesAdmin().then((r) => entrega((r.equipes || []).filter((e) => e.ativo && e.id_equipe !== operador.id_equipe).map((e) => [String(e.id_equipe), `${e.nome}${e.supervisor_nome ? ` · ${e.supervisor_nome}` : ''}`])), () => entrega([]));
    else listarSupervisoresDestinoEquipe().then((r) => entrega((r.itens || []).map((s) => [String(s.id_usuario), `Equipe de ${s.nome}`])), () => entrega([]));
    return () => { ativo = false; };
  }, [admin, operador.id_usuario]);
  const confirmar = async () => {
    setSalvando(true); setErro('');
    try {
      if (admin) await moverEquipe({ ids_operadores: [operador.id_usuario], id_equipe_destino: Number(destino), modo_escala: 'manter' });
      else await removerOperadorEquipe(operador.id_usuario, Number(destino));
      await aoConcluir(`${operador.nome} mudou de equipe.`);
    } catch (falha) { setErro(mensagem(falha, 'Não foi possível mudar de equipe.')); } finally { setSalvando(false); }
  };
  return html`<${Janela} titulo=${`Mudar de equipe · ${operador.nome}`} tamanho="pequena" onClose=${() => { if (!salvando) aoFechar(); }}
    rodape=${html`<button type="button" class="c-botao c-botao--secundario" disabled=${salvando || null} onClick=${aoFechar}>Cancelar</button>
      <button type="button" class="c-botao c-botao--principal" aria-busy=${salvando ? 'true' : null} disabled=${!destino || salvando || null} onClick=${confirmar}>${salvando ? 'Mudando…' : 'Mudar de equipe'}</button>`}>
    <div class="c-janela-corpo">
      <${Campo} rotulo="Equipe de destino" cheio=${true}>
        <select class="c-entrada" value=${destino} onChange=${(e) => setDestino(e.target.value)} disabled=${opcoes === null || null}>
          <option value="">${opcoes === null ? 'Carregando…' : opcoes.length ? 'Selecione' : 'Nenhuma equipe disponível'}</option>
          ${(opcoes || []).map(([v, t]) => html`<option key=${v} value=${v}>${t}</option>`)}
        </select>
      <//>
      <p class="c-ajuda">O operador continua com tudo; só muda a equipe e o supervisor.</p>
      ${erro ? html`<div class="c-faixa c-faixa--perigo" role="alert"><${Ic} nome="warning" /><div class="c-faixa-txt"><p>${erro}</p></div></div>` : null}
    </div><//>`;
}

// Mudar de operação: mesma rota da Monitoria (POST /monitoria/usuarios/{id}/transferir-operacao). O servidor exige de 1 a 2
// supervisores do destino; por isso o campo "Supervisor no destino" (não consta da amostra, é exigência do servidor).
function JanelaMudarOperacao({ operador, aoFechar, aoConcluir }) {
  const [dados, setDados] = useState(null);
  const [origem, setOrigem] = useState((operador.operacoes || []).length === 1 ? operador.operacoes[0] : '');
  const [destino, setDestino] = useState('');
  const [sups, setSups] = useState([]);
  const [supervisoresDestino, setSupervisoresDestino] = useState(null);
  const [salvando, setSalvando] = useState(false);
  const [erro, setErro] = useState('');
  useEffect(() => {
    let ativo = true;
    lerContextoMonitoria()
      .then((ctx) => ativo && setDados({ operacoes: (ctx?.operacoes || []).filter((o) => o.ativo) }))
      .catch((e) => { if (ativo) { setDados({ operacoes: [] }); setErro(mensagem(e, 'Não foi possível carregar as operações.')); } });
    return () => { ativo = false; };
  }, [operador.id_usuario]);
  // Supervisores ativos do destino: rota de /equipes (a lista da Monitoria não devolve supervisor para quem é supervisor).
  useEffect(() => {
    let ativo = true;
    setSupervisoresDestino(null);
    if (destino) listarSupervisoresOperacaoEquipe(destino).then((r) => ativo && setSupervisoresDestino(r.itens || []), (e) => { if (ativo) { setSupervisoresDestino([]); setErro(mensagem(e, 'Não foi possível listar os supervisores do destino.')); } });
    return () => { ativo = false; };
  }, [destino]);
  const nomeOp = (chave) => dados?.operacoes.find((o) => o.chave === chave)?.nome || chave;
  const destinos = (dados?.operacoes || []).filter((o) => !(operador.operacoes || []).includes(o.chave));
  const supervisores = supervisoresDestino || [];
  const alternar = (id) => setSups((atual) => (atual.includes(id) ? atual.filter((x) => x !== id) : atual.length < 2 ? [...atual, id] : atual));
  const confirmar = async () => {
    setSalvando(true); setErro('');
    try {
      await transferirOperacaoUsuario(operador.id_usuario, { origem, destino, supervisores: sups.map(Number), id_substituto: null, justificativa: '' });
      await aoConcluir(`${operador.nome} foi transferido de ${nomeOp(origem)} para ${nomeOp(destino)}.`);
    } catch (falha) { setErro(mensagem(falha, 'Não foi possível mudar de operação.')); } finally { setSalvando(false); }
  };
  return html`<${Janela} titulo=${`Mudar de operação · ${operador.nome}`} tamanho="pequena" onClose=${() => { if (!salvando) aoFechar(); }}
    rodape=${html`<button type="button" class="c-botao c-botao--secundario" disabled=${salvando || null} onClick=${aoFechar}>Cancelar</button>
      <button type="button" class="c-botao c-botao--perigo" aria-busy=${salvando ? 'true' : null} disabled=${!origem || !destino || !sups.length || salvando || null} onClick=${confirmar}>${salvando ? 'Mudando…' : 'Mudar de operação'}</button>`}>
    <div class="c-janela-corpo">
      <${Faixa} tom="perigo" icone="warning">O histórico fica na operação de origem. Os dias de escala de amanhã em diante na operação atual serão removidos e as trocas abertas, invalidadas.<//>
      ${(operador.operacoes || []).length > 1 ? html`<${Campo} rotulo="Operação de origem" cheio=${true}>
        <select class="c-entrada" value=${origem} onChange=${(e) => setOrigem(e.target.value)}><option value="">Selecione</option>${operador.operacoes.map((c) => html`<option key=${c} value=${c}>${nomeOp(c)}</option>`)}</select><//>` : null}
      <${Campo} rotulo="Operação de destino" cheio=${true}>
        <select class="c-entrada" value=${destino} disabled=${dados === null || null} onChange=${(e) => { setDestino(e.target.value); setSups([]); }}>
          <option value="">${dados === null ? 'Carregando…' : destinos.length ? 'Selecione' : 'Nenhuma operação disponível'}</option>
          ${destinos.map((o) => html`<option key=${o.chave} value=${o.chave}>${o.nome}</option>`)}
        </select>
      <//>
      ${destino ? html`<fieldset class="c-eqo-sups"><legend class="c-rotulo">Supervisor no destino (até 2)</legend>
        ${supervisoresDestino === null ? html`<p class="c-ajuda">Carregando…</p>` : supervisores.length ? supervisores.map((s) => html`<label key=${s.id_usuario} class="c-marcar"><input type="checkbox" checked=${sups.includes(s.id_usuario)} onChange=${() => alternar(s.id_usuario)} /><span>${s.nome}</span></label>`)
          : html`<p class="c-ajuda">Nenhum supervisor ativo nesta operação.</p>`}</fieldset>` : null}
      ${erro ? html`<div class="c-faixa c-faixa--perigo" role="alert"><${Ic} nome="warning" /><div class="c-faixa-txt"><p>${erro}</p></div></div>` : null}
    </div><//>`;
}

// Turnover: mesma rota e mesma regra da tela de Presença (irreversível; confirma digitando o nome).
const semAcento = (t) => String(t || '').normalize('NFD').replace(/[̀-ͯ]/g, '').trim().toLowerCase();
function JanelaTurnover({ operador, operacao, aoFechar, aoConcluir }) {
  const [data, setData] = useState(paraIso(new Date()));
  const [motivo, setMotivo] = useState('');
  const [nome, setNome] = useState('');
  const [salvando, setSalvando] = useState(false);
  const [erro, setErro] = useState('');
  const confere = Boolean(data) && semAcento(nome) === semAcento(operador.nome);
  const confirmar = async (e) => {
    e.preventDefault();
    if (!confere) return;
    setSalvando(true); setErro('');
    try { const r = await registrarTurnoverWfm({ operacao, id_operador: operador.id_usuario, data, confirmar_nome: nome, motivo: motivo.trim() }); await aoConcluir(r?.desativado ? 'Turnover registrado. O perfil foi desativado.' : `Turnover registrado. O perfil será desativado em ${dataBr(data)}.`); } catch (falha) { setErro(mensagem(falha, 'Não foi possível registrar o Turnover.')); } finally { setSalvando(false); }
  };
  return html`<${Janela} titulo=${`Registrar Turnover · ${operador.nome}`} tamanho="pequena" onClose=${() => { if (!salvando) aoFechar(); }}>
    <form class="c-janela-form" noValidate onSubmit=${confirmar}>
      <div class="c-janela-corpo">
        <p><b>Irreversível:</b> o perfil será desativado em ${data ? dataBr(data) : 'X'}; o histórico fica guardado.</p>
        <${Campo} rotulo="Data do desligamento" cheio=${true}><input class="c-entrada" type="date" value=${data} onInput=${(e) => setData(e.target.value)} /><//>
        <${Campo} rotulo="Motivo" opcional=${true} ajuda="Não registre dados de saúde ou processos." cheio=${true}><textarea class="c-entrada" rows="2" maxlength="300" value=${motivo} onInput=${(e) => setMotivo(e.target.value)}></textarea><//>
        <${Campo} rotulo=${`Digite o nome para confirmar: ${operador.nome}`} cheio=${true}><input class="c-entrada" type="text" autocomplete="off" value=${nome} onInput=${(e) => setNome(e.target.value)} /><//>
        ${erro ? html`<div class="c-faixa c-faixa--perigo" role="alert"><${Ic} nome="warning" /><div class="c-faixa-txt"><p>${erro}</p></div></div>` : null}
      </div>
      <div class="c-janela-rodape"><button type="button" class="c-botao c-botao--secundario" disabled=${salvando || null} onClick=${aoFechar}>Cancelar</button>
        <button type="submit" class="c-botao c-botao--perigo" aria-busy=${salvando ? 'true' : null} disabled=${!confere || salvando || null}>${salvando ? 'Registrando…' : 'Registrar Turnover'}</button></div>
    </form><//>`;
}

// `operador`: linha da lista ({ id_usuario, nome }). `aoAlterado`: recarrega a lista da tela (equipe/operação mudaram).
export function JanelaResumoOperador({ operador, controlador, aoFechar, aoAlterado, showToast }) {
  const [r, setR] = useState(null);
  const [erro, setErro] = useState('');
  const [pagina, setPagina] = useState(1);
  const [carregando, setCarregando] = useState(false);
  const [sub, setSub] = useState(null); // 'ferias' | 'equipe' | 'operacao' | 'turnover'
  const [versao, setVersao] = useState(0);
  const [exportando, setExportando] = useState(false);
  const [abaHist, setAbaHist] = useState('presenca');

  useEffect(() => {
    let ativo = true;
    setCarregando(true);
    lerResumoOperadorEquipe(operador.id_usuario, pagina, HIST_POR_PAGINA)
      .then((dados) => { if (ativo) { setR(dados); setErro(''); } })
      .catch((e) => { if (ativo) setErro(mensagem(e, 'Não foi possível carregar o resumo do operador.')); })
      .finally(() => ativo && setCarregando(false));
    return () => { ativo = false; };
  }, [operador.id_usuario, pagina, versao]);

  const acoes = r?.acoes || {};
  const op = r?.operador || { ...operador, operacoes: operador.operacoes || [] };
  const abrirHistorico = () => {
    try {
      const hoje = new Date();
      const ini = new Date(hoje); ini.setDate(ini.getDate() - ((r?.monitoria?.periodo_dias || 90) - 1));
      window.sessionStorage.setItem(CHAVE_SELECAO_RELATORIO, 'monitoria.historico');
      window.sessionStorage.setItem(CHAVE_FILTROS_RELATORIO, JSON.stringify({ operador: nomeLimpo(operador.nome), preset: 'personalizado', ini: paraIso(ini), fim: paraIso(hoje) }));
    } catch { /* sem storage: abre o histórico sem filtro */ }
    controlador.irParaTelaProtegida('screen-relatorios');
  };
  const exportar = async () => {
    const p = r?.presenca?.periodo;
    if (!p) return;
    setExportando(true);
    try { baixarArquivo(await exportarPresencaOperadorEquipe(operador.id_usuario, p.ini, p.fim, 'xlsx')); } catch (e) { showToast?.(mensagem(e, 'Não foi possível exportar a presença.'), 'error'); } finally { setExportando(false); }
  };
  const concluir = (alteraLista) => async (texto) => {
    setSub(null); showToast?.(texto, 'success');
    if (alteraLista) { await aoAlterado?.(); aoFechar(); } else { setVersao((v) => v + 1); aoAlterado?.(); }
  };
  const menuTransferir = [
    acoes.transferir_equipe ? { label: 'Mudar de equipe…', icon: 'users', onClick: () => setSub('equipe') } : null,
    acoes.mudar_operacao ? { label: 'Mudar de operação…', icon: 'buildings', onClick: () => setSub('operacao') } : null,
  ].filter(Boolean);
  const podeTurnover = controlador.possuiPermissao('wfm.turnover.registrar') && r?.escala?.chave;

  let corpo;
  if (erro) corpo = html`<${Estado} titulo=${erro} />`;
  else if (!r) corpo = html`<${Esqueleto} linhas=${6} />`;
  else corpo = html`
    <div class="c-contexto c-eqo-contexto"><span>Equipe <b>${op.equipe || '—'}</b></span><span>Escala <b>${r.escala?.nome || '—'}</b></span><span>Turno <b>${horario(r.turno_hoje) || 'Sem turno hoje'}</b></span></div>
    ${acoes.exportar || acoes.atribuir_ferias || menuTransferir.length ? html`<div class="c-grupo">
      ${acoes.exportar ? html`<button type="button" class="c-botao c-botao--secundario c-botao--compacto" aria-busy=${exportando ? 'true' : null} disabled=${exportando || null} onClick=${exportar}><${Ic} nome="download" />Exportar</button>` : null}
      ${acoes.atribuir_ferias ? html`<button type="button" class="c-botao c-botao--secundario c-botao--compacto" onClick=${() => setSub('ferias')}><${Ic} nome="calendar-plus" />Atribuir férias</button>` : null}
      ${menuTransferir.length ? html`<${MenuAcoes} rotulo="Transferir" texto="Transferir" icone="arrows-left-right" classeBotao="c-botao c-botao--secundario c-botao--compacto" acoes=${menuTransferir} />` : null}
    </div>` : null}
    <${Indicadores} r=${r} aoAbrirHistorico=${abrirHistorico} />
    <div class="c-eqo-bloco"><${BlocoHoje} r=${r} />
      <p class="c-eqo-sec">Próximos 7 dias</p><${ProximosDias} dias=${r.proximos_dias || []} /></div>
    <div>
      ${!r.treinamentos ? html`<p class="c-eqo-sec">Histórico de presença</p>` : html`<div class="c-abas c-eqo-abas" role="tablist" aria-label="Históricos">
        ${[['presenca', 'Histórico de presença'], ['treinamentos', 'Treinamentos']].map(([chave, rotulo]) => html`<button key=${chave} type="button" role="tab" class="c-aba" aria-selected=${String(abaHist === chave)} onClick=${() => setAbaHist(chave)}>${rotulo}</button>`)}
      </div>`}
      ${abaHist === 'presenca' ? html`<${HistoricoPresenca} hist=${r.historico_presenca} carregando=${carregando} aoPagina=${setPagina} />` : html`<${HistoricoTreinamentos} treinos=${r.treinamentos || []} />`}
    </div>`;

  return html`<${Janela} titulo=${operador.nome} tamanho="grande" onClose=${aoFechar}
      rodape=${html`${podeTurnover ? html`<button type="button" class="c-botao c-botao--secundario c-eqo-turnover" onClick=${() => setSub('turnover')}><${Ic} nome="user-minus" />Registrar Turnover</button>` : null}
        <button type="button" class="c-botao c-botao--secundario" onClick=${aoFechar}>Fechar</button>`}>
      <div class="c-janela-corpo c-eqo">${corpo}</div>
    <//>
    ${sub === 'ferias' && r ? html`<${JanelaFerias} operador=${operador} escala=${r.escala} aoFechar=${() => setSub(null)} aoConcluir=${concluir(false)} />` : null}
    ${sub === 'equipe' && r ? html`<${JanelaMudarEquipe} operador=${{ ...operador, id_equipe: op.id_equipe }} controlador=${controlador} aoFechar=${() => setSub(null)} aoConcluir=${concluir(true)} />` : null}
    ${sub === 'operacao' && r ? html`<${JanelaMudarOperacao} operador=${{ ...operador, operacoes: op.operacoes || operador.operacoes || [] }} aoFechar=${() => setSub(null)} aoConcluir=${concluir(true)} />` : null}
    ${sub === 'turnover' && r?.escala?.chave ? html`<${JanelaTurnover} operador=${operador} operacao=${r.escala.chave} aoFechar=${() => setSub(null)} aoConcluir=${concluir(true)} />` : null}`;
}

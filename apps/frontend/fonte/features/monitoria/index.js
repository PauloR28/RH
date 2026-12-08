import { html, useEffect, useState } from '../../infraestrutura-react.js?v=20261208-treinamento-provas';
import { EmptyState, LoadingState, PageIntro, PainelRh } from '../../ui/componentes-compartilhados.js?v=20261208-treinamento-provas';
import { AvatarUsuario } from '../../ui/components/layout.js?v=20261208-treinamento-provas';
import { TelaInicioOperacao } from './inicio-operacao.js?v=20261208-treinamento-provas';
import { TelaInicioOperador } from './inicio-operador.js?v=20261208-treinamento-provas';
import { useAtalhosOcultos } from '../../shared/tela-inicial.js?v=20261208-treinamento-provas';
import { IconeSvg } from '../../ui/icone.js?v=20261208-treinamento-provas';
import { resolverAvatarUrl } from '../../shared/avatares.js?v=20261208-treinamento-provas';
import { useToast } from '../../shared/hooks/use-toast.js?v=20261208-treinamento-provas';
import { useAlertasMonitoria } from '../../shared/notificacoes.js?v=20261208-treinamento-provas';
import { listarMeusTreinamentos } from '../../services/api/onboarding.js?v=20261208-treinamento-provas';
import { lerContextoWfm, listarTrocasWfm } from '../../services/api/wfm.js?v=20261208-treinamento-provas';
import { useContextoMonitoria } from './comum.js?v=20261208-treinamento-provas';
import { TelaNovaMonitoria } from './formulario.js?v=20261208-treinamento-provas';
import { ModalDetalheMonitoria } from './detalhe.js?v=20261208-treinamento-provas';
import { ListaMonitorias, TelaPlanos, TelaRelatorios } from './listas.js?v=20261208-treinamento-provas';
import { TelaDashboard } from './painel.js?v=20261208-treinamento-provas';
import { TelaFormularios } from './admin.js?v=20261208-treinamento-provas';
import { TelaCentralMonitoria } from './central.js?v=20261208-treinamento-provas';
import { ListaMonitoriasNova } from './redesign-listas.js?v=20261208-treinamento-provas';
import { TelaNovaMonitoriaRedesign } from './nova-redesign.js?v=20261208-treinamento-provas';
import { TelaPainelMonitoria } from './painel-redesign.js?v=20261208-treinamento-provas';
import { ListaFeedback, TelaPlanosNova } from './redesign-feedback-planos.js?v=20261208-treinamento-provas';
import { Esqueleto, Estado, Ic } from '../../ui/components/ds.js?v=20261208-treinamento-provas';
import { definirSelos } from '../../ui/components/selos-subbarra.js?v=20261208-treinamento-provas';
import { listarMonitorias } from '../../services/api/monitoria.js?v=20261208-treinamento-provas';

// Vertente Monitoria: um único módulo de telas, cada uma com sua rota (screen-monitoria*).
// Toda restrição é aplicada no backend (escopo por operação/equipe/perfil); a tela só
// esconde o que o perfil não pode usar.

export const ABAS_MONITORIA = [
  { tela: 'screen-monitoria-nova', rotulo: 'Nova monitoria', icone: 'add', permissao: 'monitoria.criar' },
  { tela: 'screen-monitoria-feedback', rotulo: 'Feedback', icone: 'rate_review', permissao: 'monitoria.feedback_aplicar' },
  { tela: 'screen-monitoria-contestacoes', rotulo: 'Contestações', icone: 'verified', permissao: 'monitoria.reanalisar' },
  { tela: 'screen-monitoria-minhas', rotulo: 'Minhas monitorias', icone: 'assignment_ind', permissao: 'monitoria.contestar' },
  { tela: 'screen-monitoria', rotulo: 'Histórico', icone: 'history', permissao: 'monitoria.visualizar' },
  { tela: 'screen-monitoria-dashboard', rotulo: 'Dashboard', icone: 'analytics', permissao: 'monitoria.dashboard' },
  { tela: 'screen-monitoria-planos', rotulo: 'Planos de ação', icone: 'task_alt', permissao: 'monitoria.plano_acao_visualizar' },
  { tela: 'screen-monitoria-formularios', rotulo: 'Formulários', icone: 'rule', permissao: 'monitoria.matriz' },
];

const TITULOS = {
  'screen-monitoria': ['Histórico de monitorias', 'Consulte e busque as monitorias do seu escopo.'],
  'screen-monitoria-nova': ['Nova monitoria', 'Registre uma avaliação. Depois de finalizada, ela nunca mais é alterada.'],
  'screen-monitoria-feedback': ['Feedback', 'Monitorias aguardando a aplicação do feedback.'],
  'screen-monitoria-contestacoes': ['Contestações', 'Contestações do operador para reanálise.'],
  'screen-monitoria-minhas': ['Minhas monitorias', 'Acompanhe suas avaliações, confirme ou conteste.'],
  'screen-monitoria-dashboard': ['Painel', 'Indicadores respeitam seu perfil, filtros e escopo.'],
  'screen-monitoria-planos': ['Planos de ação', 'Acompanhe a evolução dos operadores.'],
  'screen-monitoria-relatorios': ['Relatórios', 'Visualize e exporte (XLSX ou CSV) com os mesmos indicadores do dashboard.'],
  'screen-monitoria-formularios': ['Formulários de monitoria', 'Matriz de qualidade versionada por operação.'],
};

export function abaInicialMonitoria(controlador) {
  const ordem = ['screen-monitoria-minhas', 'screen-monitoria-feedback', 'screen-monitoria-contestacoes', 'screen-monitoria-dashboard', 'screen-monitoria'];
  const perfil = controlador?.estado?.perfilUsuario;
  if (perfil === 'operador') return 'screen-monitoria-minhas';
  if (perfil === 'qualidade' || perfil === 'supervisor') return 'screen-monitoria-feedback';
  return ordem.find((t) => controlador.podeAcessarTela(t)) || 'screen-monitoria';
}

export function TelaMonitoria({ controlador, telaAtual = 'screen-monitoria' }) {
  const { showToast, ToastHost } = useToast();
  const { contexto, erro, recarregar } = useContextoMonitoria();
  const [detalhe, setDetalhe] = useState(null);
  const [compartilhar, setCompartilhar] = useState(null);
  const [atualizacao, setAtualizacao] = useState(0);
  const [novoPlano, setNovoPlano] = useState(false);
  const [alertasTick, setAlertasTick] = useState(0);
  const alertas = useAlertasMonitoria(controlador, alertasTick);
  // Bolinha vermelha por aba: contestação/réplica -> Contestações; feedback pendente -> Feedback; novidades do operador -> Minhas monitorias.
  const alertaDaAba = { 'screen-monitoria-contestacoes': alertas.contestacoes, 'screen-monitoria-feedback': alertas.feedback, 'screen-monitoria-minhas': alertas.minhas };

  const abas = ABAS_MONITORIA.filter((a) => controlador.possuiPermissao(a.permissao) || controlador.podeAcessarTela(a.tela) && a.tela === 'screen-monitoria-minhas');
  const [titulo, descricao] = TITULOS[telaAtual] || TITULOS['screen-monitoria'];

  const abrirDetalhe = (ref, opcoes = {}) => {
    if (opcoes.compartilhar) return setCompartilhar(opcoes.compartilhar);
    setDetalhe(ref);
  };
  const props = { controlador, contexto, showToast };

  // Contagens das abas na sub-barra (Feedback · Contestações · Minhas monitorias): totais pendentes vindos do servidor.
  useEffect(() => {
    let ativo = true;
    const contar = (status, pode) => (pode ? listarMonitorias({ status, pagina: 1, por_pagina: 1 }).then((r) => Number(r?.total) || 0, () => 0) : Promise.resolve(0));
    Promise.all([
      contar('FEEDBACK_PENDENTE', controlador.possuiPermissao('monitoria.feedback_aplicar')),
      contar('REANALISE', controlador.possuiPermissao('monitoria.reanalisar')),
      contar('AGUARDANDO_CONFIRMACAO', controlador.estado?.perfilUsuario === 'operador'),
    ]).then(([fb, ct, mi]) => { if (ativo) definirSelos({ 'screen-monitoria-feedback': fb, 'screen-monitoria-contestacoes': ct, 'screen-monitoria-minhas': mi }); });
    return () => { ativo = false; };
  }, [telaAtual, atualizacao]);

  // Redesign Fase 15 (fatia 2): Histórico, Contestações, Minhas monitorias, Nova monitoria e Painel no desenho novo.
  // Fatia 4 (09/11/2026): Feedback e Planos de ação também. Formulários e Relatórios seguem com o conteúdo de antes.
  const REDESENHADAS = { 'screen-monitoria': 'historico', 'screen-monitoria-contestacoes': 'contestacoes', 'screen-monitoria-minhas': 'minhas', 'screen-monitoria-feedback': 'feedback', 'screen-monitoria-planos': 'planos' };
  const ehNova = telaAtual === 'screen-monitoria-nova';
  const ehPainel = telaAtual === 'screen-monitoria-dashboard';
  if (REDESENHADAS[telaAtual] || ehNova || ehPainel) {
    const ehPlanos = REDESENHADAS[telaAtual] === 'planos';
    const podeCriar = ehPlanos ? controlador.possuiPermissao('monitoria.plano_acao') : controlador.possuiPermissao('monitoria.criar');
    const rotulo = { historico: 'Histórico', contestacoes: 'Contestações', minhas: 'Minhas monitorias', feedback: 'Feedback', planos: 'Planos de ação' }[REDESENHADAS[telaAtual]] || 'Painel';
    let conteudo;
    if (erro) conteudo = html`<div class="c-tabela-caixa"><${Estado} titulo=${erro} rotuloAcao="Tentar de novo" aoAcao=${recarregar} /></div>`;
    else if (!contexto) conteudo = html`<div class="c-tabela-caixa"><${Esqueleto} linhas=${8} /></div>`;
    else if (ehNova) conteudo = html`<${TelaNovaMonitoriaRedesign} ...${props} aoConcluir=${(r) => { controlador.irParaTelaProtegida('screen-monitoria'); setTimeout(() => setDetalhe(String(r.id_monitoria)), 300); }} />`;
    else if (ehPainel) conteudo = html`<${TelaPainelMonitoria} ...${props} />`;
    else if (REDESENHADAS[telaAtual] === 'feedback') conteudo = html`<${ListaFeedback} ...${props} abrirDetalhe=${abrirDetalhe} atualizacao=${atualizacao} aoAlterou=${() => { setAtualizacao((n) => n + 1); setAlertasTick((n) => n + 1); }} />`;
    else if (ehPlanos) conteudo = html`<${TelaPlanosNova} ...${props} novoAberto=${novoPlano} aoFecharNovo=${() => setNovoPlano(false)} />`;
    else conteudo = html`<${ListaMonitoriasNova} ...${props} modo=${REDESENHADAS[telaAtual]} abrirDetalhe=${abrirDetalhe} atualizacao=${atualizacao} aoAlterou=${() => { setAtualizacao((n) => n + 1); setAlertasTick((n) => n + 1); }} />`;
    return html`
      <${PainelRh} screenId=${telaAtual} navAtiva=${telaAtual} subtituloMarca="Monitoria" placeholderBusca="Monitoria" controlador=${controlador}>
        <${ToastHost} />
        <main class="c-pagina c-conteudo">
          ${ehNova ? null : html`<div class="c-cab-linha"><h1>${rotulo}</h1>
            ${podeCriar ? html`<div class="c-cab-dir"><button type="button" class="c-botao c-botao--principal c-botao--compacto" onClick=${() => (ehPlanos ? setNovoPlano(true) : controlador.irParaTelaProtegida('screen-monitoria-nova'))}><${Ic} nome="plus" />${ehPlanos ? 'Novo plano' : 'Nova monitoria'}</button></div>` : null}</div>`}
          ${conteudo}
        </main>
        <${ModalDetalheMonitoria} referencia=${detalhe} controlador=${controlador} contexto=${contexto} showToast=${showToast}
          onClose=${() => setDetalhe(null)} onAlterou=${() => setAtualizacao((n) => n + 1)} onLida=${() => setAlertasTick((n) => n + 1)} />
      </${PainelRh}>`;
  }

  const subnav = html`
        <nav class="mon-subnav" aria-label="Seções da Monitoria">
          ${abas.map((a) => html`
            <button key=${a.tela} type="button" class=${`mon-subnav-btn ${a.tela === telaAtual ? 'is-active' : ''}`} onClick=${() => controlador.irParaTelaProtegida(a.tela)}>
              <span class="material-symbols-outlined" aria-hidden="true">${IconeSvg(a.icone)}</span>${a.rotulo}
              ${alertaDaAba[a.tela] > 0 ? html`<i class="mon-alerta-bolinha" role="img" aria-label=${`${alertaDaAba[a.tela]} novidade(s)`}></i>` : null}
            </button>`)}
        </nav>`;
  const ehFormularios = telaAtual === 'screen-monitoria-formularios';
  let corpo;
  if (erro) corpo = html`<div class="mon-alerta mon-alerta--danger" role="alert">${erro}</div>`;
  else if (!contexto) corpo = html`<${LoadingState} titulo="Carregando a Monitoria" />`;
  else if (telaAtual === 'screen-monitoria-nova') {
    corpo = html`<${TelaNovaMonitoria} ...${props} aoConcluir=${(r) => { controlador.irParaTelaProtegida('screen-monitoria'); setTimeout(() => setDetalhe(String(r.id_monitoria)), 300); }} />`;
  } else if (telaAtual === 'screen-monitoria-dashboard') corpo = html`<${TelaDashboard} ...${props} />`;
  else if (telaAtual === 'screen-monitoria-planos') corpo = html`<${TelaPlanos} ...${props} />`;
  else if (telaAtual === 'screen-monitoria-relatorios') corpo = html`<${TelaRelatorios} ...${props} />`;
  else if (telaAtual === 'screen-monitoria-formularios') corpo = html`<${TelaFormularios} ...${props} />`;
  else {
    const modo = { 'screen-monitoria-feedback': 'feedback', 'screen-monitoria-contestacoes': 'contestacoes', 'screen-monitoria-minhas': 'minhas' }[telaAtual] || 'historico';
    corpo = html`<${ListaMonitorias} ...${props} modo=${modo} abrirDetalhe=${abrirDetalhe} atualizacao=${atualizacao} />`;
  }

  return html`
    <${PainelRh} screenId=${telaAtual} navAtiva=${telaAtual} subtituloMarca="Monitoria" placeholderBusca="Monitoria" controlador=${controlador}>
      <${ToastHost} />
      ${ehFormularios && contexto && !erro ? corpo : html`
      <${PageIntro} kicker="Monitoria" title=${titulo} description=${descricao} />
      <div class="mon-shell">
        ${corpo}
      </div>`}
      <${ModalDetalheMonitoria} referencia=${detalhe} controlador=${controlador} contexto=${contexto} showToast=${showToast}
        onClose=${() => setDetalhe(null)} onAlterou=${() => setAtualizacao((n) => n + 1)} onLida=${() => setAlertasTick((n) => n + 1)} />
    </${PainelRh}>`;
}

export function TelaCentralMonitoriaConfig({ controlador }) {
  const { showToast, ToastHost } = useToast();
  const { contexto, erro, recarregar } = useContextoMonitoria();
  return html`
    <${PainelRh} screenId="screen-settings-monitoria" navAtiva="screen-settings-monitoria" subtituloMarca="Central de Monitoria" placeholderBusca="Configurações" controlador=${controlador}>
      <${ToastHost} />
      <${PageIntro} kicker="Configurações" title="Central de Monitoria" description="Prazos, guia, identidade visual por operação e zona de risco." />
      ${erro ? html`<div class="mon-alerta mon-alerta--danger" role="alert">${erro}</div>` : !contexto ? html`<${LoadingState} titulo="Carregando" />` : html`<${TelaCentralMonitoria} contexto=${contexto} showToast=${showToast} recarregarContexto=${recarregar} />`}
    </${PainelRh}>`;
}

// ---------------------------------------------------------------------------
// Início por sessões (todos os perfis, exceto Administrador e Gestor): saudação com
// nome e avatar + uma div por sessão a que o perfil tem acesso.
// ---------------------------------------------------------------------------
const SESSOES = [
  { id: 'curriculos', titulo: 'Caixa de Currículos', icone: 'badge', desc: 'Candidatos, e-mails e banco de talentos.', telas: ['screen-candidates', 'screen-email-inbox', 'screen-talent-bank'] },
  { id: 'processos', titulo: 'Processos', icone: 'checklist', desc: 'Processos seletivos, entrevistas e decisões.', telas: ['screen-processes', 'screen-interviews', 'screen-process-decisions'] },
  { id: 'provas', titulo: 'Provas', icone: 'quiz', desc: 'Conecta Provas e resultados.', telas: ['screen-generated-exams', 'screen-provas-configuracao'] },
  { id: 'gestao', titulo: 'Gestão', icone: 'analytics', desc: 'Indicadores, calendário e mural.', telas: ['screen-dashboard-funil', 'screen-analysis-candidates', 'screen-calendario', 'screen-mural'] },
  { id: 'drive', titulo: 'Drive', icone: 'cloud', desc: 'Arquivos e documentos.', telas: ['screen-onedrive-files'] },
  { id: 'treinamentos', titulo: 'Central de Treinamento', icone: 'school', desc: 'Treinamentos, trilhas e atribuições.', telas: ['screen-training', 'screen-training-mine', 'screen-training-trilhas'] },
  { id: 'monitoria', titulo: 'Monitorias', icone: 'fact_check', desc: 'Avaliações de qualidade, feedback e indicadores.', telas: ['__monitoria__'] },
  { id: 'equipe', titulo: 'Equipes e Turnos', icone: 'groups', desc: 'Sua equipe, presença, monitorias, escala, horários e mural.', telas: ['screen-equipes-controle'] },
  { id: 'wfm', titulo: 'Turnos e Plantões', icone: 'calendar_month', desc: 'Escala, presença e calendário da operação.', telas: ['screen-wfm-dia', 'screen-wfm-minha-escala', 'screen-wfm', 'screen-wfm-presenca', 'screen-wfm-painel', 'screen-wfm-jornadas', 'screen-wfm-cadastros'] },
  { id: 'relatorios', titulo: 'Relatórios e Históricos', icone: 'table_chart', desc: 'Relatórios, históricos e exportações em um só lugar.', telas: ['screen-relatorios'] },
  { id: 'configuracoes', titulo: 'Configurações', icone: 'settings', desc: 'Usuários e configurações do sistema.', telas: ['screen-settings-users', 'screen-settings'] },
];

export function sessoesDoUsuario(controlador, { ocultarTreinamentosSemAgenda = false } = {}) {
  const permissoes = controlador.estado.permissoesUsuario || [];
  const usaMestras = permissoes.some((p) => p.startsWith('sessao.'));
  return SESSOES.map((sessao) => {
    if (usaMestras && !controlador.possuiPermissao(`sessao.${sessao.id}.acessar`)) return null;
    if (sessao.id === 'treinamentos' && ocultarTreinamentosSemAgenda) return null;
    const destino = sessao.id === 'monitoria'
      ? (controlador.possuiPermissao('monitoria.visualizar') || controlador.possuiPermissao('monitoria.dashboard') ? abaInicialMonitoria(controlador) : null)
      : sessao.telas.find((tela) => controlador.podeAcessarTela(tela));
    return destino ? { ...sessao, destino } : null;
  }).filter(Boolean);
}

// Trocas de plantão à espera do usuário (responder como colega ou aprovar): alimenta a bolinha de "Turnos e Plantões".
function useTrocasParaMim(habilitado) {
  const [total, setTotal] = useState(0);
  useEffect(() => {
    if (!habilitado) return undefined;
    let ativo = true;
    (async () => {
      try {
        const ctx = await lerContextoWfm();
        const chaves = (ctx?.operacoes || []).filter((o) => o.escala_ativa !== false).map((o) => o.chave);
        const listas = await Promise.all(chaves.map((c) => listarTrocasWfm(c).then((r) => r.itens || [], () => [])));
        if (ativo) setTotal(listas.flat().filter((t) => t.pode_responder || t.pode_decidir).length);
      } catch { if (ativo) setTotal(0); }
    })();
    return () => { ativo = false; };
  }, [habilitado]);
  return total;
}

export function TelaInicioPorSessoes({ controlador, moduloOperacao = false }) {
  const estado = controlador.estado;
  const nome = estado.nomeUsuarioAutenticado || estado.usuarioAutenticado || '';
  const avatar = resolverAvatarUrl(estado.avatarUsuario);
  const alertas = useAlertasMonitoria(controlador);
  const trocasPendentes = useTrocasParaMim(controlador.possuiPermissao('wfm.troca.visualizar'));
  // Atalhos escondidos em Configurações › Início dos módulos: só saem do Início, a seção continua no menu.
  const ehOperadorPerfil = estado.perfilUsuario === 'operador';
  const atalhosOcultos = useAtalhosOcultos(ehOperadorPerfil || moduloOperacao ? 'operacao' : 'rh');

  // O Operador só usa a Central de Treinamento como autoatendimento dos
  // próprios treinamentos atribuídos (sem onboarding.criar/editar/gerenciar) —
  // a div só aparece na Início por sessões quando há algo agendado para ele.
  // Outros perfis (RH, Gestor, Supervisor...) administram a área e continuam
  // vendo a div independente de haver treinamento agendado.
  const ehOperador = estado.perfilUsuario === 'operador';
  const [temTreinamentoAgendado, setTemTreinamentoAgendado] = useState(!ehOperador);
  useEffect(() => {
    if (!ehOperador) return undefined;
    let ativo = true;
    listarMeusTreinamentos()
      .then((lista) => { if (ativo) setTemTreinamentoAgendado(Array.isArray(lista) && lista.length > 0); })
      .catch(() => { if (ativo) setTemTreinamentoAgendado(false); });
    return () => { ativo = false; };
  }, [ehOperador]);

  const sessoes = sessoesDoUsuario(controlador, {
    ocultarTreinamentosSemAgenda: ehOperador && !temTreinamentoAgendado,
  });
  // Início da Operação (Etapa 8, 17/11/2026): Supervisor e todo perfil no módulo Operação (menos o Operador, que tem o
  // Início próprio). Mesmo desenho do Início do Supervisor de 08/11, com os blocos de Configurações › Início dos módulos.
  if (estado.perfilUsuario === 'supervisor' || (moduloOperacao && !ehOperador)) {
    return html`<${TelaInicioOperacao} controlador=${controlador} sessoes=${sessoes} alertasMonitoria=${alertas.total} trocasPendentes=${trocasPendentes} />`;
  }
  // Operador: Início no desenho novo (cabeçalho com "Seu dia", atalhos e Precisa de você) — amostra da Fase 14 (DEC-086).
  if (ehOperador) return html`<${TelaInicioOperador} controlador=${controlador} sessoes=${sessoes} atalhosOcultos=${atalhosOcultos} />`;
  const sessoesVisiveis = sessoes.filter((s) => !atalhosOcultos.has(s.id));
  return html`
    <${PainelRh} screenId="screen-menu" navAtiva="screen-menu" subtituloMarca="Início" placeholderBusca="Conecta" controlador=${controlador}>
      <div class="mon-inicio">
        <div class="mon-saudacao">
          <${AvatarUsuario} avatar=${avatar} nome=${nome} tamanho=${56} />
          <div><h1>Olá, ${(nome || '').split(' ')[0] || 'bem-vindo(a)'}!</h1><span class="mon-muted">${estado.perfilUsuarioNome || ''} · escolha por onde começar.</span></div>
        </div>
        ${sessoesVisiveis.length ? html`
          <div class="mon-sessoes">
            ${sessoesVisiveis.map((s) => html`
              <button key=${s.id} type="button" class="mon-sessao" onClick=${() => controlador.irParaTelaProtegida(s.destino)}>
                <span class="material-symbols-outlined" aria-hidden="true">${IconeSvg(s.icone)}</span>
                <strong>${s.titulo}</strong><span class="desc">${s.desc}</span>
                ${s.id === 'monitoria' && alertas.total > 0 ? html`<i class="mon-alerta-bolinha mon-alerta-bolinha--canto" role="img" aria-label=${`${alertas.total} novidade(s) em monitorias`}></i>` : null}
                ${s.id === 'wfm' && trocasPendentes > 0 ? html`<i class="mon-alerta-bolinha mon-alerta-bolinha--canto" role="img" aria-label=${`${trocasPendentes} troca(s) de plantão aguardando você`}></i>` : null}
              </button>`)}
          </div>` : html`<${EmptyState} icon="lock" title="Nenhuma sessão liberada" text="Seu perfil ainda não tem acesso a nenhuma sessão. Fale com o Administrador." />`}
      </div>
    </${PainelRh}>`;
}

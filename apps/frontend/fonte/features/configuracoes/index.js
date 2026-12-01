import { html, useEffect, useMemo, useState } from '../../infraestrutura-react.js';
import { AbasConsole, AvisoConsole, CabecalhoConsole, CampoConsole, CardDados, CardResumo, EstadoConsole, IconeCx, InterruptorCx, PaginaConsole, PilulaStatus, idAba, idPainel } from '../../ui/components/console-primitivas.js?v=20261022-equipes';
import { BuscaGlobalTopbar } from '../../ui/busca-global.js';
import {
  alterarStatusUsuario,
  aprovarSolicitacaoAlteracaoEmailApi,
  atualizarAutomacaoNotificacoes,
  atualizarItemConfiguracao,
  atualizarPermissoesPerfil,
  atualizarUsuario,
  criarItemConfiguracao,
  criarUsuario,
  criarUsuarioRapido,
  desativarItemConfiguracao,
  excluirUsuario,
  lerAutomacaoNotificacoes,
  lerCandidatosProcessos,
  listarCatalogoConfiguracoes,
  listarLogsAuditoria,
  listarPerfis,
  listarPermissoes,
  listarSolicitacoesAlteracaoEmailApi,
  listarUsuarios,
  redefinirSenhaUsuario,
  rejeitarSolicitacaoAlteracaoEmailApi,
} from '../../app/controlador-aplicacao.js';
import { canonicalizeCandidateStatus } from '../../shared/process-flow.js';
import { formatarDataHora } from '../../shared/helpers-visuais.js';
import { baixarBlob, obterItensPaginados } from '../../utilitarios.js';
import { excluirItemConfiguracao, lerModulosUsuario, redefinirMfaUsuario, salvarModulosUsuario } from '../../services/api/settings.js?v=20261116-modulos';
import { BlocoModulos, mudancasModulos, valoresDosModulos } from './modulos-acesso.js?v=20261116-modulos';
import { definirModuloDaPermissao } from '../../services/api/modulos.js';
import { NOMES_MODULOS } from '../../modulos/registro.js?v=20261201-chat-r10';
import { listarOperacoes } from '../../services/api/operations.js';
import { PainelTelaInicialPerfil } from './tela-inicial-config.js?v=20261111-atalhos-ocultos';
import { ModalConfirmacaoAcao, PageIntro, PainelRh } from '../../ui/componentes-compartilhados.js';
import { ModalPadrao } from '../../ui/components/modals.js?v=20261112-modulo-unico2';
import { definirTema, obterTemaSalvo, proximoTema } from '../../shared/tema.js';
import { AREA_PROCESSOS, areaAtiva } from '../../shared/areas.js';
import { definirOrientacoesAtivas, useOrientacoesGlobais } from '../../ui/tour-guiado.js?v=20261022-guia';
import { AVATARES_ILUSTRADOS, resolverAvatarUrl } from '../../shared/avatares.js';
import {
  CATEGORIAS_NOTIFICACAO,
  categoriasNotificacaoVisiveis,
  lerCoresNotificacao,
  lerPreferenciasNotificacao,
  salvarCorNotificacao,
  salvarPreferenciasNotificacao,
} from '../../shared/notificacoes.js?v=20261111-notif';
import { IconeSvg } from '../../ui/icone.js';
import { MenuAcoesProcesso } from '../../ui/components/menu-acoes.js?v=20260930-label';
import {
  AbaEquipesCatalogos,
  AbaLogsMonitoria,
  CamposVinculosMonitoria,
  ModalTransferirOperacao,
  ModalTransferirSupervisao,
  PERFIS_MONITORIA,
  VINCULOS_INICIAIS,
  validarVinculosMonitoria,
} from './monitoria-config.js?v=20261112-modulo-unico2';
import { vincularContratoOperadorWfm } from '../../services/api/wfm.js?v=20261112-modulo-unico2';
import { salvarVinculosUsuarioMonitoria } from '../../services/api/monitoria.js';
import { ModalCadastroEmMassa } from './usuarios-massa.js';
import { SelectMultiplo } from '../monitoria/comum.js';
import { Campo, Estado, Faixa, Ic, MenuAcoes, Segmento, Selo } from '../../ui/components/ds.js';
import { AbaAmbienteOperacao } from './ambiente-operacao.js?v=20261112-modulo-unico2';
import { PerfisPermissoes } from './perfis-permissoes.js?v=20261116-modulos';
import { obterEstadoModulos } from '../../modulos/estado.js?v=20261201-chat-r10';
import { CentralAcessos } from './central-acessos.js?v=20261201-chat-r10';
import { ConfigPaineis } from './paineis.js?v=20261115-painel-v6';
import { BlocoAvisosChat } from '../chat/avisos.js?v=20261201-chat-r10';

// Unidade (Central de Acessos, Etapa 3): operação ou setor, e o ÚNICO módulo a que pertence (nunca o núcleo).
const TIPOS_UNIDADE = [{ value: 'operacao', label: 'Operação' }, { value: 'setor', label: 'Setor' }];
const MODULOS_UNIDADE_PADRAO = [{ chave: 'tecnologia', nome: 'Tecnologia' }, { chave: 'rh', nome: 'RH' }, { chave: 'operacao', nome: 'Operação' }];
function modulosDaUnidade() {
  const lista = (obterEstadoModulos()?.modulos || []).filter((m) => m && m.chave && m.chave !== 'core');
  return lista.length ? lista : MODULOS_UNIDADE_PADRAO;
}
function nomeModuloUnidade(chave) {
  return (modulosDaUnidade().find((m) => m.chave === chave) || {}).nome || chave || 'Operação';
}

const ABAS = [
  { id: 'usuarios', tela: 'screen-settings-users', label: 'Usuários', permissao: 'usuarios.visualizar', icon: 'person' },
  { id: 'perfis', tela: 'screen-settings-profiles', label: 'Perfis e permissões', permissao: 'configuracoes.visualizar', icon: 'admin_panel_settings' },
  { id: 'acessos', tela: 'screen-settings-acessos', label: 'Acessos', permissao: 'configuracoes.visualizar', icon: 'lock' },
  { id: 'paineis', tela: 'screen-settings-paineis', label: 'Painéis', permissao: 'painel.configurar', icon: 'insights' },
  { id: 'operacoes', tela: 'screen-settings-operations', label: 'Unidades', permissao: 'configuracoes.visualizar', icon: 'apartment' },
  { id: 'notificacoes', tela: 'screen-settings-notifications', label: 'Notificações', permissao: 'notificacoes.configurar', icon: 'notifications_active' },
  { id: 'logs', tela: 'screen-settings-logs', label: 'Logs', permissao: 'logs.visualizar', icon: 'history_edu' },
  // Administração da Monitoria (função do Administrador): equipes/catálogos. Os logs da Monitoria
  // ficam numa sub-aba da aba Logs.
  { id: 'equipes-catalogos', tela: 'screen-settings-monitoria-equipes', label: 'Equipes e catálogos', permissao: 'monitoria.equipes', icon: 'groups', somenteAdmin: true },
  { id: 'ambiente', tela: 'screen-settings-environment', label: 'Ambiente', permissao: '', icon: 'tune' },
];
// Redesign da tela de Perfis e permissões (Correções.txt, rodada 10/set/2026):
// os ~20 módulos granulares de permissão (rbac.py) são agrupados nestas 7
// "sessões" — o mesmo recorte que o usuário navega no Conecta — para que o
// perfil selecionado mostre uma sessão por vez em vez de todos os módulos
// abertos ao mesmo tempo (era o que tornava a tela "absurdamente longa").
const SESSOES_PERMISSAO = [
  { id: 'curriculos', modulo: 'rh', label: 'Caixa de Currículos', icon: 'badge', modulos: ['Candidatos', 'Vagas'] },
  { id: 'processos', modulo: 'rh', label: 'Processos', icon: 'checklist', modulos: ['Processos', 'Entrevistas', 'Etapas e Trilhas'] },
  { id: 'provas', modulo: 'rh', label: 'Provas', icon: 'quiz', modulos: ['Provas', 'Fit Cultural'] },
  { id: 'gestao', modulo: 'core', label: 'Gestão', icon: 'analytics', modulos: ['Geral', 'Relatórios', 'Calendário', 'Notificações', 'Mural'] },
  { id: 'relatorios', modulo: 'core', label: 'Relatórios e Históricos', icon: 'table_chart', modulos: ['Relatórios e Históricos'] },
  { id: 'painel', modulo: 'core', label: 'Painel', icon: 'insights', modulos: ['Painel'] },
  { id: 'chat', modulo: 'core', label: 'Chat', icon: 'chat', modulos: ['Chat'] },
  { id: 'drive', modulo: 'core', label: 'Drive', icon: 'cloud', modulos: ['OneDrive', 'Documentos'] },
  { id: 'treinamentos', modulo: 'core', label: 'Treinamentos', icon: 'school', modulos: ['Onboarding'] },
  { id: 'monitoria', modulo: 'operacao', label: 'Monitoria', icon: 'fact_check', modulos: ['Monitoria'] },
  { id: 'wfm', modulo: 'operacao', label: 'Turnos e Plantões', icon: 'calendar_month', modulos: ['WFM'] },
  { id: 'equipe', modulo: 'operacao', label: 'Equipes e Turnos', icon: 'groups', modulos: ['Equipes'] },
  { id: 'diario', modulo: 'operacao', label: 'Diário de bordo', icon: 'notebook', modulos: ['Diário de bordo'] },
  { id: 'chamados', modulo: 'tecnologia', label: 'Suporte TI (Chamados)', icon: 'support_agent', modulos: ['Chamados'] },
  {
    id: 'configuracoes',
    modulo: 'tecnologia',
    label: 'Configurações',
    icon: 'settings',
    modulos: ['Configurações', 'Usuários', 'LGPD', 'E-mails', 'Templates de Documentos', 'Central de Ajuda', 'Operações', 'Logs', 'Políticas'],
  },
];

// Modularização: a árvore de Perfis e permissões agrupa as sessões por MÓDULO (RH, Operação, Tecnologia e Núcleo).
const ORDEM_MODULOS_PERMISSAO = ['rh', 'operacao', 'tecnologia', 'core'];
const NOME_MODULO_PERMISSAO = { ...NOMES_MODULOS, core: 'Núcleo' };

// Ícone por perfil na árvore de Perfis e permissões — antes todo perfil usava
// o mesmo ícone genérico "badge"; um por papel ajuda a distinguir a lista
// de relance. IDs batem com rbac.py (ROLE_INTERN, ROLE_DP, etc.).
const ICONE_POR_PERFIL = {
  estagiario: 'school',
  dp: 'assignment_ind',
  gestor: 'supervisor_account',
  rh: 'groups',
  candidato: 'person_search',
  administrador: 'admin_panel_settings',
  funcionario: 'badge',
  supervisor: 'shield_person',
  operador: 'support_agent',
  qualidade: 'fact_check',
  control_desk: 'monitoring',
  tecnico_junior: 'support_agent',
  tecnico_pleno: 'support_agent',
  tecnico_senior: 'support_agent',
  analista_ti: 'admin_panel_settings',
};

function ToggleSwitch({ checked, disabled, onChange }) {
  return html`
    <label class=${`c24-toggle-switch ${disabled ? 'is-disabled' : ''}`.trim()}>
      <input type="checkbox" checked=${checked} disabled=${disabled} onChange=${onChange} />
      <span class="c24-toggle-switch-track"><span class="c24-toggle-switch-thumb"></span></span>
    </label>
  `;
}

const ABA_POR_TELA = ABAS.reduce((mapa, aba) => ({ ...mapa, [aba.tela]: aba.id }), {
  'screen-settings': 'usuarios',
  'screen-settings-monitoria-logs': 'logs',
});

const FORM_USUARIO_INICIAL = {
  id_usuario: '',
  nome: '',
  sobrenome: '',
  email: '',
  login: '',
  senha: '',
  perfil: 'estagiario',
  cargo: '',
  status: 'Ativo',
  provedor_autenticacao: 'microsoft',
  operacoes: [],
  justificativa: '',
};

const FORM_ITEM_INICIAL = {
  id_item: '',
  chave: '',
  nome: '',
  tipoUnidade: 'operacao',
  modulo: 'operacao',
  descricao: '',
  categoria: '',
  criticidade: 'operacional',
  tags: '',
  aplicavel: 'todos',
  permissoes: '',
  payloadJson: '{}',
  ativo: true,
  justificativa: '',
  cliente: '',
  modalidadeOperacao: '',
  slaAtendimento: '',
  headcountPrevisto: '',
  softwaresUtilizados: '',
  sistemasAcesso: [],
  duracaoMinutos: '',
  toleranciaMinutos: '',
  subCausas: '',
  corTag: '#2563eb',
  finalidadeOperacao: '',
  segmentoMercado: '',
  areaSegmento: '',
  unidadeTipo: '',
  unidadeEnderecosHibrido: [],
  unidadeEnderecoCliente: '',
  jornadasTrabalho: [],
  turnoEscala: '',
  necessitaDisponibilidade: false,
  descricaoCliente: '',
  descricaoAtividades: '',
};

const SISTEMA_ACESSO_INICIAL = { nome: '', descricao: '' };

const TIPOS_OPERACAO = ['Receptivo', 'Ativo', 'Misto'];

const FINALIDADES_OPERACAO = [
  'SAC',
  'Suporte Técnico',
  'Televendas e Telemarketing',
  'Cobranças',
  'Pesquisa de Mercado',
  'Retenção',
];

const SEGMENTOS_MERCADO = [
  'Saúde e Bem-Estar',
  'Entretenimento e Esportes',
  'Plataformas de Serviço e Tecnologia (SaaS)',
  'Setores Industriais',
  'Infraestrutura de Alta Complexidade',
  'Setor Financeiro e Seguros',
  'Turismo, Viagens e Logística',
  'Serviços Públicos e Cidadania',
  'Indústria Automotiva e Mobilidade',
  'Varejo Especializado e Bens de Consumo',
  'Setor Imobiliário e Construção Civil',
  'Defesa, Segurança e Jurídico',
  'Outros Segmentos Emergentes',
  'Outros',
];

const AREAS_POR_SEGMENTO = {
  'Saúde e Bem-Estar': ['Hospitais e Clínicas', 'Planos de Saúde', 'Telemedicina', 'Farmácias e Laboratórios'],
  'Entretenimento e Esportes': ['Clubes de Futebol (Sócios-Torcedores)', 'Plataformas de Streaming', 'Casas de Apostas (Betting)'],
  'Plataformas de Serviço e Tecnologia (SaaS)': ['Marketplaces e E-commerce', 'Aplicativos de Delivery e Mobilidade', 'Plataformas de RH e Educação (EdTechs)'],
  'Setores Industriais': ['Plataformas Petrolíferas e Energia', 'Telecomunicações', 'Saneamento e Distribuição de Energia'],
  'Infraestrutura de Alta Complexidade': ['Plataformas Petrolíferas e Energia', 'Telecomunicações', 'Saneamento e Distribuição de Energia'],
  'Setor Financeiro e Seguros': ['Bancos Digitais e Tradicionais', 'Seguradoras'],
};

const JORNADAS_OPERACAO = [
  { value: '6x1', label: '6x1 (6 horas diárias / 36h semanais)' },
  { value: '5x2', label: '5x2 (8 horas diárias / 44h semanais)' },
  { value: '12x36', label: 'Escala 12x36' },
];

const ENDERECO_PRINCIPAL_CHAVE = 'ENDERECO_PRINCIPAL_EMPRESA';

const ENDERECO_PRINCIPAL_INICIAL = {
  id_item: '',
  rua: '',
  numero: '',
  complemento: '',
  bairro: '',
  cidade: '',
  uf: '',
  cep: '',
};

const UNIDADE_TIPOS_OPERACAO = [
  { value: 'em_loco', label: 'Em loco (endereço principal da empresa)' },
  { value: 'homeoffice', label: 'Home Office' },
  { value: 'hibrido', label: 'Híbrido' },
  { value: 'alocado_cliente', label: 'Alocado ao cliente' },
];

const CATALOGO_ICONS = {
  geral: 'settings',
  operacoes: 'apartment',
};

// Usuários no desenho novo (DEC-072) ─────────────────────────────────
const DIA_MS = 24 * 60 * 60 * 1000;

// "hoje 08:12", "ontem 18:40", "há 32 dias" (até 60) ou "12/10".
function formatarAcessoCurto(valor) {
  const data = new Date(valor);
  if (Number.isNaN(data.getTime())) return '—';
  const dois = (n) => String(n).padStart(2, '0');
  const hora = `${dois(data.getHours())}:${dois(data.getMinutes())}`;
  const inicioHoje = new Date();
  inicioHoje.setHours(0, 0, 0, 0);
  if (data >= inicioHoje) return `hoje ${hora}`;
  if (data >= new Date(inicioHoje.getTime() - DIA_MS)) return `ontem ${hora}`;
  const dias = Math.floor((inicioHoje.getTime() - data.getTime()) / DIA_MS) + 1;
  if (dias >= 30 && dias <= 60) return `há ${dias} dias`;
  const ano = data.getFullYear() !== inicioHoje.getFullYear() ? `/${data.getFullYear()}` : '';
  return `${dois(data.getDate())}/${dois(data.getMonth() + 1)}${ano}`;
}

function rotuloEntrada(provedor) {
  const valor = String(provedor || '').trim().toLowerCase();
  if (valor === 'microsoft') return 'Microsoft';
  if (valor === 'ambos') return 'Microsoft e senha';
  return 'Senha';
}

// Ativo · Inativo · Bloqueado · Sem acesso há 30 dias (ativo, mas parado: ajuda a achar contas esquecidas).
function usuarioParado30(usuario) {
  const referencia = usuario?.ultimo_acesso || usuario?.criado_em;
  if (!referencia) return false;
  const data = new Date(referencia);
  return !Number.isNaN(data.getTime()) && Date.now() - data.getTime() > 30 * DIA_MS;
}

function situacaoUsuario(usuario) {
  const status = String(usuario?.status || 'Ativo').trim().toLowerCase();
  if (status === 'bloqueado') return { chave: 'bloqueado', rotulo: 'Bloqueado', tom: 'perigo', icone: 'lock' };
  if (status === 'inativo') return { chave: 'inativo', rotulo: 'Inativo', tom: 'neutro', icone: 'prohibit' };
  if (usuarioParado30(usuario)) return { chave: 'parado30', rotulo: 'Sem acesso há 30 dias', tom: 'atencao', icone: 'warning' };
  return { chave: 'ativo', rotulo: 'Ativo', tom: 'sucesso', icone: 'check-circle' };
}

const STATUS_USUARIO = ['', 'Ativo', 'Inativo', 'Bloqueado'];
const STATUS_ITEM = [
  { value: 'todos', label: 'Todos' },
  { value: 'ativo', label: 'Ativos' },
  { value: 'inativo', label: 'Inativos' },
];

function normalizarLista(valor) {
  return Array.isArray(valor) ? valor : [];
}

function textoSeguro(valor, fallback = '-') {
  if (valor === undefined || valor === null || valor === '') return fallback;
  if (typeof valor === 'string' || typeof valor === 'number' || typeof valor === 'boolean') {
    return String(valor);
  }
  if (typeof valor === 'object') {
    return (
      valor.nome ||
      valor.label ||
      valor.titulo ||
      valor.id ||
      valor.chave ||
      fallback
    );
  }
  return String(valor);
}

const valoresTipoAcesso = (provedor) => { const p = String(provedor || 'local').toLowerCase(); return p === 'ambos' ? ['local', 'microsoft'] : [p === 'microsoft' ? 'microsoft' : 'local']; };

function normalizarBusca(valor) {
  return String(valor || '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .trim();
}

function formatarData(valor) {
  if (!valor) return '-';
  const data = new Date(valor);
  if (Number.isNaN(data.getTime())) return String(valor);
  return data.toLocaleString('pt-BR', {
    day: '2-digit',
    month: '2-digit',
    year: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  });
}

function formatarAtualizacao(valor) {
  if (!valor) return 'Última atualização: aguardando atualização';
  return `Última atualização: hoje às ${valor.toLocaleTimeString('pt-BR', {
    hour: '2-digit',
    minute: '2-digit',
  })}`;
}

function obterIntervaloPaginacao(paginacao) {
  const total = Number(paginacao?.totalItens || 0);
  if (!total) return '0-0';
  const tamanho = Number(paginacao?.tamanhoPagina || paginacao?.itens?.length || 1);
  const inicio = (Number(paginacao?.paginaAtual || 1) - 1) * tamanho + 1;
  const fim = Math.min(total, inicio + Number(paginacao?.itens?.length || 0) - 1);
  return `${inicio}-${fim}`;
}

function hojeSemHora() {
  const data = new Date();
  data.setHours(0, 0, 0, 0);
  return data;
}

function textoCampos(...campos) {
  return normalizarBusca(campos.filter(Boolean).join(' '));
}

function contarPor(lista, predicado) {
  return normalizarLista(lista).filter(predicado).length;
}

function obterStatusTone(status) {
  const texto = normalizarBusca(status);
  if (texto === 'ativo' || texto === 'sucesso') return 'success';
  if (texto === 'bloqueado' || texto === 'falha' || texto === 'critica') return 'danger';
  if (texto === 'inativo' || texto === 'rascunho') return 'muted';
  return 'info';
}

function dividirCsv(valor) {
  return String(valor || '')
    .split(',')
    .map((item) => item.trim())
    .filter(Boolean);
}

function formatarCsv(valor) {
  if (Array.isArray(valor)) return valor.join(', ');
  return String(valor || '');
}

function agruparPermissoes(permissoes) {
  return normalizarLista(permissoes).reduce((mapa, permissao) => {
    const modulo = permissao.modulo || 'Outros';
    mapa[modulo] = mapa[modulo] || [];
    mapa[modulo].push(permissao);
    return mapa;
  }, {});
}

function permissaoEstaAtiva(perfil, chave) {
  return normalizarLista(perfil?.permissoes).includes(chave);
}

function formatarPayloadLog(valor) {
  if (valor === undefined || valor === null || valor === '') return '-';
  if (typeof valor === 'object') return JSON.stringify(valor, null, 2);
  try {
    return JSON.stringify(JSON.parse(valor), null, 2);
  } catch (error) {
    return String(valor);
  }
}

function inferirCriticidadeLog(log) {
  if (log?.sucesso === false) return 'Falha';
  const acao = normalizarBusca(log?.acao);
  if (
    acao.includes('excluir') ||
    acao.includes('desativar') ||
    acao.includes('bloquear') ||
    acao.includes('permiss') ||
    acao.includes('senha')
  ) {
    return 'Crítica';
  }
  return 'Operacional';
}

function Icone({ name, className = '' }) {
  return html`
    <span class=${`material-symbols-outlined ${className}`.trim()} aria-hidden="true">${IconeSvg(name)}</span>
  `;
}

// Redesign 10/set/2026 (achado transversal nº3, ver design/wireframes/
// README.md): trocado de fundo pastel liso (.c24-badge) para o mesmo
// padrão contorno+ponto (rh-status-pill) já usado no resto do app — um
// só ponto de mudança corrige as ~12 chamadas deste componente no arquivo.
function Badge({ label, tone = 'info' }) {
  const classe = tone === 'success' ? 'is-finished' : tone === 'danger' ? 'is-unsaved' : tone === 'muted' ? '' : 'is-neutral';
  return html`<span class=${`rh-status-pill ${classe}`}>${label}</span>`;
}

function StatCard({ icon, label, value, helper, tone = 'blue' }) {
  return html`
    <article class=${`c24-stat-card is-${tone}`}>
      <span class="c24-stat-icon"><${Icone} name=${icon} /></span>
      <span class="c24-stat-label">${label}</span>
      <strong>${value}</strong>
      ${helper ? html`<small>${helper}</small>` : null}
    </article>
  `;
}

function StatGrid({ items }) {
  return html`
    <div class="c24-stat-grid">
      ${items.map(
    (item) => html`
          <${StatCard}
            key=${item.label}
            icon=${item.icon}
            label=${item.label}
            value=${item.value}
            helper=${item.helper}
            tone=${item.tone}
          />
        `,
  )}
    </div>
  `;
}

function EmptyPanel({ icon = 'inbox', title, text, action = null }) {
  return html`
    <div class="c24-empty-state">
      <${Icone} name=${icon} />
      <h3>${title}</h3>
      <p>${text}</p>
      ${action}
    </div>
  `;
}

function FilterField({ label, icon = 'filter_alt', children }) {
  return html`
    <label class="c24-filter-field">
      <span><${Icone} name=${icon} />${label}</span>
      ${children}
    </label>
  `;
}

function PaginacaoCompacta({ paginacao, onChange, label = '' }) {
  if (!paginacao) return null;
  const totalPaginas = Math.max(1, Number(paginacao.totalPaginas || 1));
  const paginaAtual = Math.min(Math.max(1, Number(paginacao.paginaAtual || 1)), totalPaginas);
  return html`
    <div class="c24-pagination">
      <span>
        ${label || `Mostrando ${obterIntervaloPaginacao(paginacao)} de ${paginacao.totalItens} resultados`}
      </span>
      <div class="c24-pagination-actions">
        <button
          type="button"
          class="c24-page-btn"
          aria-label="Página anterior"
          disabled=${paginaAtual <= 1}
          onClick=${() => onChange(paginaAtual - 1)}
        >
          <${Icone} name="chevron_left" />
        </button>
        ${Array.from({ length: totalPaginas }, (_, indice) => indice + 1).map(
    (pagina) => html`
            <button
              key=${pagina}
              type="button"
              class=${`c24-page-btn ${pagina === paginaAtual ? 'is-active' : ''}`.trim()}
              onClick=${() => onChange(pagina)}
            >
              ${pagina}
            </button>
          `,
  )}
        <button
          type="button"
          class="c24-page-btn"
          aria-label="Próxima página"
          disabled=${paginaAtual >= totalPaginas}
          onClick=${() => onChange(paginaAtual + 1)}
        >
          <${Icone} name="chevron_right" />
        </button>
      </div>
    </div>
  `;
}

function BotaoAba({ aba, ativa, onClick }) {
  return html`
    <button
      type="button"
      class=${`c24-pill-tab ${ativa ? 'is-active' : ''}`.trim()}
      onClick=${onClick}
    >
      <${Icone} name=${aba.icon} />
      ${aba.label}
    </button>
  `;
}

export function TelaConfiguracoesSistema({ controlador, telaAtual = 'screen-settings-users' }) {
  const ehAdministrador = controlador.estado?.perfilUsuario === 'administrador';
  const abasPermitidas = ABAS.filter((aba) => controlador.possuiPermissao(aba.permissao) && (!aba.somenteAdmin || ehAdministrador));
  const [abaAtiva, setAbaAtiva] = useState(
    ABA_POR_TELA[telaAtual] || abasPermitidas[0]?.id || 'usuarios',
  );
  const [carregando, setCarregando] = useState(true);
  const [erro, setErro] = useState('');
  const [feedback, setFeedback] = useState('');
  const [ultimaAtualizacao, setUltimaAtualizacao] = useState(null);
  const [usuarios, setUsuarios] = useState([]);
  const [operacoesDisponiveis, setOperacoesDisponiveis] = useState([]);
  const [perfis, setPerfis] = useState([]);
  // Perfis mantidos por compatibilidade (ex.: Funcionário, do app) não aparecem nas listas.
  const perfisVisiveis = useMemo(() => perfis.filter((perfil) => !perfil.oculto), [perfis]);
  const [permissoes, setPermissoes] = useState([]);
  const [catalogo, setCatalogo] = useState([]);
  const [formEndereco, setFormEndereco] = useState({ ...ENDERECO_PRINCIPAL_INICIAL });
  const [editandoEndereco, setEditandoEndereco] = useState(false);
  const [salvandoEndereco, setSalvandoEndereco] = useState(false);
  const [logs, setLogs] = useState([]);
  const [automacaoNotificacoes, setAutomacaoNotificacoes] = useState({
    email_automatico_ativo: false,
    lembretes_automaticos_ativos: false,
  });
  const [salvandoAutomacao, setSalvandoAutomacao] = useState(false);
  const [temaAmbiente, setTemaAmbiente] = useState(() => obterTemaSalvo());
  const orientacoesAmbiente = useOrientacoesGlobais();
  const [preferenciasNotificacaoAmbiente, setPreferenciasNotificacaoAmbiente] = useState(
    () => lerPreferenciasNotificacao(),
  );
  const [salvandoAvatar, setSalvandoAvatar] = useState(false);
  const [avatarExpandido, setAvatarExpandido] = useState(false);
  const [nomeDraft, setNomeDraft] = useState(() => controlador?.estado?.nomeUsuarioAutenticado || '');
  const [sobrenomeDraft, setSobrenomeDraft] = useState(() => controlador?.estado?.sobrenomeUsuarioAutenticado || '');
  const [cargoDraft, setCargoDraft] = useState(() => controlador?.estado?.cargoUsuarioAutenticado || '');
  const [salvandoPerfil, setSalvandoPerfil] = useState(false);
  const [errosPerfil, setErrosPerfil] = useState({});
  const [emailDraft, setEmailDraft] = useState('');
  const [salvandoEmail, setSalvandoEmail] = useState(false);
  const [formLoginLocalAmbiente, setFormLoginLocalAmbiente] = useState({ novaSenha: '', confirmarSenha: '' });
  const [mostrarFormLoginLocalAmbiente, setMostrarFormLoginLocalAmbiente] = useState(false);
  const [editandoLoginAmbiente, setEditandoLoginAmbiente] = useState(false);
  const [salvandoLoginLocalAmbiente, setSalvandoLoginLocalAmbiente] = useState(false);
  const [salvandoProvedorAmbiente, setSalvandoProvedorAmbiente] = useState(false);
  const [solicitacoesEmailPendentes, setSolicitacoesEmailPendentes] = useState([]);
  const [decidindoSolicitacaoEmailId, setDecidindoSolicitacaoEmailId] = useState('');
  const [abaAmbiente, setAbaAmbiente] = useState('perfil');
  const [coresNotificacaoAmbiente, setCoresNotificacaoAmbiente] = useState(() => lerCoresNotificacao());
  const [formSenhaAmbiente, setFormSenhaAmbiente] = useState({ senhaAtual: '', novaSenha: '', confirmarNovaSenha: '' });
  const [salvandoSenhaAmbiente, setSalvandoSenhaAmbiente] = useState(false);
  const [erroSenhaAmbiente, setErroSenhaAmbiente] = useState('');
  const [formUsuario, setFormUsuario] = useState(FORM_USUARIO_INICIAL);
  const [vinculosMon, setVinculosMon] = useState(VINCULOS_INICIAIS);
  const [abaOperacao, setAbaOperacao] = useState('cadastro');
  const [secaoOperacao, setSecaoOperacao] = useState('identificacao');
  const [operacaoExcluir, setOperacaoExcluir] = useState(null);
  const [excluindoOperacao, setExcluindoOperacao] = useState(false);
  const [secoesComErro, setSecoesComErro] = useState([]);
  const [subAbaLogs, setSubAbaLogs] = useState(telaAtual === 'screen-settings-monitoria-logs' ? 'monitoria' : 'sistema');
  const [transferindoSupervisao, setTransferindoSupervisao] = useState(false);
  const [transferindoOperacao, setTransferindoOperacao] = useState(false);
  const [cadastrandoEmMassa, setCadastrandoEmMassa] = useState(false);
  const [usuarioSelecionadoId, setUsuarioSelecionadoId] = useState('');
  const [criandoUsuario, setCriandoUsuario] = useState(false);
  // "Criar usuário rápido" — nome, e-mail e senha para candidatos aprovados
  // que vão fazer treinamento; a atribuição do treinamento em si fica com a
  // Gestão de Treinamentos, não aqui.
  const [drawerUsuarioRapidoAberto, setDrawerUsuarioRapidoAberto] = useState(false);
  const [formUsuarioRapido, setFormUsuarioRapido] = useState({ nome: '', email: '', senha: '' });
  const [candidatosAprovados, setCandidatosAprovados] = useState([]);
  const [carregandoCandidatosAprovados, setCarregandoCandidatosAprovados] = useState(false);
  const [salvandoUsuarioRapido, setSalvandoUsuarioRapido] = useState(false);
  const [erroUsuarioRapido, setErroUsuarioRapido] = useState('');
  const [buscaCandidatoRapido, setBuscaCandidatoRapido] = useState('');
  const [filtrosUsuarios, setFiltrosUsuarios] = useState({
    busca: '',
    status: '',
    perfil: '',
    area: '',
    acesso: '',
  });
  const [painelFiltrosUsuariosAberto, setPainelFiltrosUsuariosAberto] = useState(false);
  const [paginaUsuarios, setPaginaUsuarios] = useState(1);
  // Tabela densa de 25 por página (DEC-072).
  const [tamanhoPaginaUsuarios] = useState(25);
  const [perfilSelecionadoId, setPerfilSelecionadoId] = useState('');
  const [permissoesPerfilDraft, setPermissoesPerfilDraft] = useState([]);
  const [buscaPermissao, setBuscaPermissao] = useState('');
  const [mostrarSomenteAtivas, setMostrarSomenteAtivas] = useState(false);
  const [perfilComparadoId, setPerfilComparadoId] = useState('');
  const [comparacaoPerfis, setComparacaoPerfis] = useState({ a: '', b: '' });
  const [justificativaPerfil, setJustificativaPerfil] = useState('');
  const [sessaoPermissaoAtiva, setSessaoPermissaoAtiva] = useState(SESSOES_PERMISSAO[0].id);
  const [perfisDesbloqueados, setPerfisDesbloqueados] = useState(false);
  const [tipoCatalogo, setTipoCatalogo] = useState('');
  const [listaCatalogoRecolhida, setListaCatalogoRecolhida] = useState(true);
  const [formItem, setFormItem] = useState(FORM_ITEM_INICIAL);
  const enderecoPrincipalItem = useMemo(
    () => (catalogo.find((secao) => secao.tipo === 'geral')?.items || []).find(
      (item) => item.chave === ENDERECO_PRINCIPAL_CHAVE,
    ),
    [catalogo],
  );
  const [filtrosCatalogo, setFiltrosCatalogo] = useState({ busca: '', status: 'todos', tipo: '', modulo: '' });
  const [filtrosLogs, setFiltrosLogs] = useState({
    busca: '',
    modulo: '',
    acao: '',
    usuario: '',
    criticidade: '',
    status: '',
    periodo: '',
  });
  const [paginaLogs, setPaginaLogs] = useState(1);
  const [logExpandidoId, setLogExpandidoId] = useState('');
  const [salvando, setSalvando] = useState(false);
  const [menuUsuarioAbertoId, setMenuUsuarioAbertoId] = useState('');
  const [menuUsuarioPosicao, setMenuUsuarioPosicao] = useState(null);
  const [drawerUsuarioAberto, setDrawerUsuarioAberto] = useState(false);
  const [modoEdicaoUsuario, setModoEdicaoUsuario] = useState(false);
  const [confirmandoExclusaoUsuario, setConfirmandoExclusaoUsuario] = useState(false);
  // Bloco "Módulos" do cadastro (16/nov/2026): o que veio do servidor e o que está marcado no formulário.
  const [modulosUsuario, setModulosUsuario] = useState({ itens: [], valores: {}, carregando: false, erro: '' });

  useEffect(() => {
    if (!drawerUsuarioAberto || !formUsuario.perfil) return undefined;
    let vivo = true;
    // Usuário novo: id 0 = só o padrão do perfil escolhido.
    const id = criandoUsuario ? 0 : formUsuario.id_usuario;
    if (id === undefined || id === null || id === '') return undefined;
    setModulosUsuario((atual) => ({ ...atual, carregando: true, erro: '' }));
    lerModulosUsuario(id, formUsuario.perfil)
      .then((dados) => { if (vivo) setModulosUsuario({ itens: dados?.modulos || [], valores: valoresDosModulos(dados?.modulos), carregando: false, erro: '' }); })
      .catch((falha) => { if (vivo) setModulosUsuario({ itens: [], valores: {}, carregando: false, erro: falha?.message || 'Não foi possível carregar os módulos.' }); });
    return () => { vivo = false; };
  }, [drawerUsuarioAberto, criandoUsuario, formUsuario.id_usuario, formUsuario.perfil]);

  const permissoesPorModulo = useMemo(() => agruparPermissoes(permissoes), [permissoes]);
  const permissoesFiltradasPorModulo = useMemo(() => {
    const termo = normalizarBusca(buscaPermissao);
    return Object.entries(permissoesPorModulo)
      .map(([modulo, itens]) => [
        modulo,
        itens.filter((permissao) => {
          const ativa = permissoesPerfilDraft.includes(permissao.chave);
          if (mostrarSomenteAtivas && !ativa) return false;
          if (!termo) return true;
          return textoCampos(modulo, permissao.chave, permissao.descricao).includes(termo);
        }),
      ])
      .filter(([, itens]) => itens.length > 0);
  }, [permissoesPorModulo, buscaPermissao, mostrarSomenteAtivas, permissoesPerfilDraft]);
  const secaoCatalogoAtiva = useMemo(
    () => catalogo.find((secao) => secao.tipo === tipoCatalogo) || catalogo[0] || null,
    [catalogo, tipoCatalogo],
  );
  const perfilSelecionado = useMemo(
    () => perfis.find((perfil) => perfil.id === perfilSelecionadoId) || null,
    [perfis, perfilSelecionadoId],
  );
  const perfilComparado = useMemo(
    () => perfis.find((perfil) => perfil.id === perfilComparadoId) || null,
    [perfis, perfilComparadoId],
  );
  const abaRenderizada = abasPermitidas.some((aba) => aba.id === abaAtiva)
    ? abaAtiva
    : abasPermitidas[0]?.id || '';

  useEffect(() => {
    if (abaRenderizada === 'operacoes') setTipoCatalogo('operacoes');
  }, [abaRenderizada]);

  const fecharDrawerUsuario = () => {
    setDrawerUsuarioAberto(false);
    setMenuUsuarioAbertoId('');
    setMenuUsuarioPosicao(null);
    setConfirmandoExclusaoUsuario(false);
  };

  useEffect(() => {
    if (telaAtual === 'screen-settings-monitoria-logs') setSubAbaLogs('monitoria');
  }, [telaAtual]);

  useEffect(() => {
    const abaDaRota = ABA_POR_TELA[telaAtual];
    if (abaDaRota && abaDaRota !== abaAtiva) {
      setAbaAtiva(abaDaRota);
    }
  }, [telaAtual, abaAtiva]);

  // Correções.txt item 2: feedback (toast de sucesso/erro) não pode
  // sobreviver a uma troca de aba/tela — limpa ao trocar de aba e também
  // por timeout, mesmo que o timeout anterior ainda não tenha disparado.
  useEffect(() => {
    setFeedback('');
    setErro('');
  }, [abaAtiva]);

  useEffect(() => {
    if (!feedback) return undefined;
    const timer = window.setTimeout(() => setFeedback(''), 4000);
    return () => window.clearTimeout(timer);
  }, [feedback]);

  useEffect(() => {
    if (!abasPermitidas.some((aba) => aba.id === abaAtiva)) {
      setAbaAtiva(abasPermitidas[0]?.id || 'usuarios');
    }
  }, [abasPermitidas.map((aba) => aba.id).join('|'), abaAtiva]);

  useEffect(() => {
    if (!perfis.length) {
      setPerfilSelecionadoId('');
      return;
    }
    if (perfilSelecionadoId && !perfis.some((perfil) => perfil.id === perfilSelecionadoId)) {
      setPerfilSelecionadoId('');
      return;
    }
    // Perfis e permissões abre já com um perfil selecionado (o primeiro da lista, ou o último aberto).
    if (!perfilSelecionadoId && abaRenderizada === 'perfis' && perfisVisiveis.length) setPerfilSelecionadoId(perfisVisiveis[0].id);
  }, [perfis, perfilSelecionadoId, abaRenderizada]);

  useEffect(() => {
    setPermissoesPerfilDraft(normalizarLista(perfilSelecionado?.permissoes));
    setJustificativaPerfil('');
  }, [perfilSelecionado?.id, normalizarLista(perfilSelecionado?.permissoes).join('|')]);

  useEffect(() => {
    if (criandoUsuario) return;
    if (!usuarios.length) {
      setUsuarioSelecionadoId('');
      setFormUsuario(FORM_USUARIO_INICIAL);
      return;
    }
    if (!usuarioSelecionadoId || !usuarios.some((usuario) => String(usuario.id_usuario) === String(usuarioSelecionadoId))) {
      setUsuarioSelecionadoId(usuarios[0].id_usuario);
    }
  }, [usuarios, usuarioSelecionadoId, criandoUsuario]);

  useEffect(() => {
    if (criandoUsuario) {
      setFormUsuario(FORM_USUARIO_INICIAL);
      return;
    }
    const usuario = usuarios.find((item) => String(item.id_usuario) === String(usuarioSelecionadoId));
    if (!usuario) return;
    setFormUsuario({
      ...FORM_USUARIO_INICIAL,
      ...usuario,
      id_usuario: textoSeguro(usuario.id_usuario, ''),
      nome: textoSeguro(usuario.nome, ''),
      sobrenome: textoSeguro(usuario.sobrenome, ''),
      email: textoSeguro(usuario.email, ''),
      login: textoSeguro(usuario.login, ''),
      perfil: textoSeguro(usuario.perfil || usuario.perfil_id, FORM_USUARIO_INICIAL.perfil),
      status: textoSeguro(usuario.status, FORM_USUARIO_INICIAL.status),
      provedor_autenticacao: textoSeguro(usuario.provedor_autenticacao, 'local'),
      operacoes: Array.isArray(usuario.operacoes) ? usuario.operacoes : [],
      senha: '',
      justificativa: '',
    });
  }, [usuarioSelecionadoId, criandoUsuario, usuarios]);

  const carregarAba = async (aba) => {
    setCarregando(true);
    setErro('');
    try {
      const tarefas = [];
      if (aba === 'usuarios' && controlador.possuiPermissao('usuarios.visualizar')) {
        tarefas.push(listarUsuarios().then((valor) => setUsuarios(normalizarLista(valor))));
        tarefas.push(
          listarOperacoes().then((valor) =>
            setOperacoesDisponiveis(Array.isArray(valor) ? valor : valor?.itens || []),
          ),
        );
      }
      if (aba === 'usuarios' && controlador.possuiPermissao('usuarios.alterar_email')) {
        tarefas.push(carregarSolicitacoesEmailPendentes());
      }
      // Perfis mostra quantas pessoas usam cada perfil (DEC-073): a lista de usuários vem do cache.
      if (aba === 'perfis' && controlador.possuiPermissao('usuarios.visualizar')) {
        tarefas.push(listarUsuarios().then((valor) => setUsuarios(normalizarLista(valor))));
      }
      if ((aba === 'usuarios' || aba === 'perfis') && controlador.possuiPermissao('configuracoes.visualizar')) {
        tarefas.push(listarPerfis().then((valor) => setPerfis(normalizarLista(valor))));
      }
      if (aba === 'perfis' && controlador.possuiPermissao('configuracoes.visualizar')) {
        tarefas.push(listarPermissoes().then((valor) => setPermissoes(normalizarLista(valor))));
      }
      if ((aba === 'operacoes' || aba === 'catalogos') && controlador.possuiPermissao('configuracoes.visualizar')) {
        tarefas.push(
          listarCatalogoConfiguracoes().then((valor) => {
            const secoes = normalizarLista(valor?.sections);
            setCatalogo(secoes);
            setTipoCatalogo((atual) =>
              secoes.some((secao) => secao.tipo === atual) ? atual : secoes[0]?.tipo || '',
            );
          }),
        );
      }
      if (aba === 'notificacoes' && controlador.possuiPermissao('notificacoes.configurar')) {
        tarefas.push(
          lerAutomacaoNotificacoes().then((valor) => {
            setAutomacaoNotificacoes({
              email_automatico_ativo: Boolean(valor?.email_automatico_ativo),
              lembretes_automaticos_ativos: Boolean(valor?.lembretes_automaticos_ativos),
            });
          }),
        );
      }
      if (aba === 'logs' && controlador.possuiPermissao('logs.visualizar')) {
        tarefas.push(listarLogsAuditoria({ limit: 160 }).then((valor) => setLogs(normalizarLista(valor))));
      }

      const resultados = await Promise.allSettled(tarefas);
      const falha = resultados.find((item) => item.status === 'rejected');
      if (falha) {
        setErro(falha.reason?.message || 'Não foi possível carregar as configurações desta aba.');
      }
      setUltimaAtualizacao(new Date());
    } finally {
      setCarregando(false);
    }
  };

  useEffect(() => {
    if (abaRenderizada) carregarAba(abaRenderizada);
  }, [abaRenderizada]);

  useEffect(() => {
    if (!drawerUsuarioAberto) return undefined;
    const fecharComEsc = (event) => {
      if (event.key === 'Escape') fecharDrawerUsuario();
    };
    document.addEventListener('keydown', fecharComEsc);
    return () => document.removeEventListener('keydown', fecharComEsc);
  }, [drawerUsuarioAberto]);

  useEffect(() => {
    if (!menuUsuarioAbertoId) return undefined;
    const fecharMenu = () => {
      setMenuUsuarioAbertoId('');
      setMenuUsuarioPosicao(null);
    };
    const fecharComEsc = (event) => {
      if (event.key === 'Escape') fecharMenu();
    };
    document.addEventListener('click', fecharMenu);
    document.addEventListener('keydown', fecharComEsc);
    window.addEventListener('resize', fecharMenu);
    window.addEventListener('scroll', fecharMenu, true);
    return () => {
      document.removeEventListener('click', fecharMenu);
      document.removeEventListener('keydown', fecharComEsc);
      window.removeEventListener('resize', fecharMenu);
      window.removeEventListener('scroll', fecharMenu, true);
    };
  }, [menuUsuarioAbertoId]);

  const selecionarUsuario = (usuario) => {
    setErro('');
    setCriandoUsuario(false);
    setUsuarioSelecionadoId(usuario.id_usuario);
    setFormUsuario({
      ...FORM_USUARIO_INICIAL,
      ...usuario,
      id_usuario: textoSeguro(usuario.id_usuario, ''),
      nome: textoSeguro(usuario.nome, ''),
      sobrenome: textoSeguro(usuario.sobrenome, ''),
      email: textoSeguro(usuario.email, ''),
      login: textoSeguro(usuario.login, ''),
      perfil: textoSeguro(usuario.perfil || usuario.perfil_id, FORM_USUARIO_INICIAL.perfil),
      cargo: textoSeguro(usuario.cargo, ''),
      status: textoSeguro(usuario.status, FORM_USUARIO_INICIAL.status),
      provedor_autenticacao: textoSeguro(usuario.provedor_autenticacao, 'local'),
      operacoes: Array.isArray(usuario.operacoes) ? usuario.operacoes : [],
      senha: '',
      justificativa: '',
    });
    setMenuUsuarioAbertoId('');
    setMenuUsuarioPosicao(null);
    setConfirmandoExclusaoUsuario(false);
    setModoEdicaoUsuario(false);
    setDrawerUsuarioAberto(true);
  };

  const iniciarNovoUsuario = () => {
    setErro('');
    setCriandoUsuario(true);
    setUsuarioSelecionadoId('');
    setFormUsuario(FORM_USUARIO_INICIAL);
    setMenuUsuarioAbertoId('');
    setMenuUsuarioPosicao(null);
    setConfirmandoExclusaoUsuario(false);
    setModoEdicaoUsuario(true);
    setDrawerUsuarioAberto(true);
  };

  const salvarUsuario = async (event) => {
    event.preventDefault();
    const email = String(formUsuario.email || '').trim().toLowerCase();
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
      setErro('Informe um e-mail válido.');
      return;
    }
    const perfilMonitoria = PERFIS_MONITORIA.includes(formUsuario.perfil);
    const operacoesSelecionadas = Array.isArray(formUsuario.operacoes) ? formUsuario.operacoes : [];
    if (perfilMonitoria) {
      const errosVinculos = validarVinculosMonitoria(formUsuario.perfil, operacoesSelecionadas, vinculosMon);
      if (errosVinculos.length) {
        setErro(errosVinculos.join(' '));
        return;
      }
    }
    setSalvando(true);
    setErro('');
    setFeedback('');
    try {
      const payload = {
        nome: formUsuario.nome,
        sobrenome: formUsuario.sobrenome,
        email,
        login: formUsuario.login || email,
        perfil: formUsuario.perfil,
        cargo: formUsuario.cargo,
        status: formUsuario.status,
        provedor_autenticacao: formUsuario.provedor_autenticacao,
        operacoes: operacoesSelecionadas,
        justificativa: formUsuario.justificativa,
      };
      const gravarVinculosMonitoria = (idUsuario) => salvarVinculosUsuarioMonitoria(idUsuario, {
        operacoes: operacoesSelecionadas,
        supervisores: formUsuario.perfil === 'operador' ? vinculosMon.supervisores : [],
        id_equipe: formUsuario.perfil === 'operador' && vinculosMon.id_equipe ? Number(vinculosMon.id_equipe) : null,
        turno: ['operador', 'supervisor'].includes(formUsuario.perfil) ? vinculosMon.turno || null : null,
        canais: ['operador', 'supervisor'].includes(formUsuario.perfil) ? vinculosMon.canais || [] : [],
      });
      // Contrato de jornada (Turnos e Plantões): só o Operador; grava quando o contrato mudou e vale a partir da data informada.
      const gravarContratoWfm = async (idUsuario) => {
        if (formUsuario.perfil !== 'operador' || !vinculosMon.id_contrato || !operacoesSelecionadas[0]) return;
        if (String(vinculosMon.id_contrato) === String(vinculosMon.contrato_atual)) return;
        const hoje = new Date();
        const vigenciaIni = vinculosMon.vigencia_ini || `${hoje.getFullYear()}-${String(hoje.getMonth() + 1).padStart(2, '0')}-${String(hoje.getDate()).padStart(2, '0')}`;
        await vincularContratoOperadorWfm(idUsuario, { operacao: operacoesSelecionadas[0], id_contrato: Number(vinculosMon.id_contrato), vigencia_ini: vigenciaIni });
      };
      const mudouModulos = mudancasModulos(modulosUsuario.itens, modulosUsuario.valores);
      const gravarModulos = async (idUsuario) => {
        if (!idUsuario || !Object.keys(mudouModulos).length) return;
        await salvarModulosUsuario(idUsuario, mudouModulos, formUsuario.justificativa || 'Módulos alterados no cadastro do usuário.');
      };
      if (formUsuario.id_usuario) {
        await atualizarUsuario(formUsuario.id_usuario, payload);
        await gravarModulos(formUsuario.id_usuario);
        if (perfilMonitoria) await gravarVinculosMonitoria(formUsuario.id_usuario);
        await gravarContratoWfm(formUsuario.id_usuario);
        if (formUsuario.senha) {
          await redefinirSenhaUsuario(formUsuario.id_usuario, {
            senha: formUsuario.senha,
            justificativa: formUsuario.justificativa || 'Senha redefinida em Configurações.',
          });
        }
        setFeedback('Usuário atualizado com sucesso.');
      } else {
        const criado = await criarUsuario({ ...payload, senha: formUsuario.senha });
        if (criado?.id_usuario) {
          try {
            await gravarModulos(criado.id_usuario);
          } catch (falhaModulos) {
            setCriandoUsuario(false);
            setDrawerUsuarioAberto(false);
            await carregarAba(abaRenderizada);
            setErro(`Usuário criado, mas os módulos não foram salvos: ${falhaModulos?.message || 'erro desconhecido'}. Abra o usuário para completar.`);
            return;
          }
        }
        if (perfilMonitoria && criado?.id_usuario) {
          try {
            await gravarVinculosMonitoria(criado.id_usuario);
            await gravarContratoWfm(criado.id_usuario);
          } catch (falhaVinculos) {
            // O usuário já existe: avisa e recarrega a lista para não sugerir que nada foi criado.
            setCriandoUsuario(false);
            setDrawerUsuarioAberto(false);
            await carregarAba(abaRenderizada);
            setErro(`Usuário criado, mas os vínculos da Monitoria (turno, canais, equipe) não foram salvos: ${falhaVinculos?.message || 'erro desconhecido'}. Abra o usuário para completar.`);
            return;
          }
        }
        setFeedback('Usuário criado com sucesso.');
      }
      setCriandoUsuario(false);
      setDrawerUsuarioAberto(false);
      await carregarAba(abaRenderizada);
    } catch (error) {
      setErro(error?.message || 'Não foi possível salvar o usuário.');
    } finally {
      setSalvando(false);
    }
  };

  const abrirCriacaoUsuarioRapido = async () => {
    setFormUsuarioRapido({ nome: '', email: '', senha: '' });
    setErroUsuarioRapido('');
    setBuscaCandidatoRapido('');
    setDrawerUsuarioRapidoAberto(true);
    setCarregandoCandidatosAprovados(true);
    try {
      const candidatos = await lerCandidatosProcessos();
      const aprovados = (Array.isArray(candidatos) ? candidatos : []).filter(
        (candidato) =>
          canonicalizeCandidateStatus(candidato.status_fluxo || candidato.status_candidato) === 'Aprovado',
      );
      setCandidatosAprovados(aprovados);
    } catch (error) {
      setErroUsuarioRapido('Não foi possível carregar a lista de candidatos aprovados.');
    } finally {
      setCarregandoCandidatosAprovados(false);
    }
  };

  const fecharUsuarioRapido = () => {
    setDrawerUsuarioRapidoAberto(false);
    setErroUsuarioRapido('');
  };

  const selecionarCandidatoAprovadoRapido = (candidato) => {
    setFormUsuarioRapido({
      ...formUsuarioRapido,
      nome: candidato.nome_candidato || candidato.nome || '',
      email: candidato.email || '',
    });
  };

  const salvarUsuarioRapido = async (event) => {
    event.preventDefault();
    const email = String(formUsuarioRapido.email || '').trim().toLowerCase();
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
      setErroUsuarioRapido('Informe um e-mail válido.');
      return;
    }
    if (!formUsuarioRapido.nome.trim()) {
      setErroUsuarioRapido('Informe o nome.');
      return;
    }
    if (!formUsuarioRapido.senha) {
      setErroUsuarioRapido('Informe uma senha.');
      return;
    }
    setSalvandoUsuarioRapido(true);
    setErroUsuarioRapido('');
    try {
      await criarUsuarioRapido({ nome: formUsuarioRapido.nome.trim(), email, senha: formUsuarioRapido.senha });
      setFeedback('Usuário de treinamento criado com sucesso. A atribuição do treinamento fica a cargo da Gestão de Treinamentos.');
      setDrawerUsuarioRapidoAberto(false);
      await carregarAba(abaRenderizada);
    } catch (error) {
      setErroUsuarioRapido(error?.message || 'Não foi possível criar o usuário.');
    } finally {
      setSalvandoUsuarioRapido(false);
    }
  };

  const candidatosAprovadosFiltrados = candidatosAprovados.filter((candidato) => {
    const termo = buscaCandidatoRapido.trim().toLowerCase();
    if (!termo) return true;
    return String(candidato.nome_candidato || candidato.nome || '').toLowerCase().includes(termo)
      || String(candidato.email || '').toLowerCase().includes(termo);
  });

  const alterarStatus = async (usuario, acao) => {
    setErro('');
    setFeedback('');
    try {
      await alterarStatusUsuario(usuario.id_usuario, {
        acao,
        justificativa: `Status alterado por Configurações: ${acao}.`,
      });
      setFeedback('Status do usuário atualizado.');
      await carregarAba(abaRenderizada);
    } catch (error) {
      setErro(error?.message || 'Não foi possível alterar o status do usuário.');
    }
  };

  const redefinirMfa = async (usuario) => {
    if (!window.confirm(`Redefinir o MFA de ${usuario.nome || usuario.email}? A pessoa precisará configurar novamente no próximo acesso.`)) return;
    setErro('');
    setFeedback('');
    try {
      await redefinirMfaUsuario(usuario.id_usuario, 'MFA redefinido por Configurações.');
      setFeedback('MFA do usuário redefinido.');
    } catch (error) {
      setErro(error?.message || 'Não foi possível redefinir o MFA do usuário.');
    }
  };

  const desativarUsuario = async (usuario) => {
    if (!window.confirm(`Desativar o usuário ${usuario.nome || usuario.email}?`)) return;
    setErro('');
    setFeedback('');
    try {
      await alterarStatusUsuario(usuario.id_usuario, {
        acao: 'desativar',
        justificativa: 'Desativação por Configurações.',
      });
      setFeedback('Usuário desativado.');
      await carregarAba(abaRenderizada);
    } catch (error) {
      setErro(error?.message || 'Não foi possível desativar o usuário.');
    }
  };

  const excluirUsuarioSelecionado = async () => {
    if (!formUsuario.id_usuario || !controlador.possuiPermissao('usuarios.excluir')) return;
    setSalvando(true);
    setErro('');
    setFeedback('');
    try {
      await excluirUsuario(formUsuario.id_usuario, 'Exclusão solicitada em Configurações.');
      setFeedback('Usuário excluído com sucesso.');
      fecharDrawerUsuario();
      setCriandoUsuario(false);
      setUsuarioSelecionadoId('');
      setFormUsuario(FORM_USUARIO_INICIAL);
      await carregarAba(abaRenderizada);
    } catch (error) {
      setErro(error?.message || 'Não foi possível excluir o usuário.');
    } finally {
      setSalvando(false);
    }
  };

  useEffect(() => {
    if (!enderecoPrincipalItem) return;
    const payload = enderecoPrincipalItem.payload || {};
    setFormEndereco({
      id_item: enderecoPrincipalItem.id_item || '',
      rua: payload.rua || '',
      numero: payload.numero || '',
      complemento: payload.complemento || '',
      bairro: payload.bairro || '',
      cidade: payload.cidade || '',
      uf: payload.uf || '',
      cep: payload.cep || '',
    });
  }, [enderecoPrincipalItem]);

  const salvarEnderecoPrincipal = async (event) => {
    event.preventDefault();
    setSalvandoEndereco(true);
    setErro('');
    setFeedback('');
    try {
      const data = {
        chave: ENDERECO_PRINCIPAL_CHAVE,
        nome: 'Endereço principal da empresa',
        descricao: '',
        categoria: 'endereco_empresa',
        payload: {
          rua: formEndereco.rua,
          numero: formEndereco.numero,
          complemento: formEndereco.complemento,
          bairro: formEndereco.bairro,
          cidade: formEndereco.cidade,
          uf: formEndereco.uf,
          cep: formEndereco.cep,
        },
        ativo: true,
        justificativa: 'Endereço principal da empresa (Configurações > Operações).',
      };
      if (formEndereco.id_item) {
        await atualizarItemConfiguracao('geral', formEndereco.id_item, data);
      } else {
        await criarItemConfiguracao('geral', data);
      }
      setFeedback('Endereço principal atualizado.');
      setEditandoEndereco(false);
      await carregarAba('operacoes');
    } catch (error) {
      setErro(error?.message || 'Não foi possível salvar o endereço principal.');
    } finally {
      setSalvandoEndereco(false);
    }
  };

  const editarItem = (item) => {
    const payload = item.payload || {};
    setFormItem({
      id_item: item.id_item || '',
      chave: item.chave || '',
      nome: item.nome || '',
      tipoUnidade: item.tipo_unidade || 'operacao',
      modulo: item.modulo || 'operacao',
      descricao: item.descricao || '',
      categoria: item.categoria || '',
      criticidade: payload.criticidade || payload.severidade || 'operacional',
      tags: formatarCsv(payload.tags),
      aplicavel: payload.aplicavel || payload.aplicavel_a || 'todos',
      permissoes: formatarCsv(payload.permissoes),
      payloadJson: JSON.stringify(payload || {}, null, 2),
      ativo: Boolean(item.ativo),
      justificativa: '',
      cliente: payload.cliente || '',
      modalidadeOperacao: payload.modalidade || '',
      slaAtendimento: payload.sla_atendimento || '',
      headcountPrevisto: payload.headcount_previsto ? String(payload.headcount_previsto) : '',
      softwaresUtilizados: formatarCsv(payload.softwares_utilizados),
      sistemasAcesso: normalizarLista(payload.sistemas_acesso).map((sistema) => ({
        nome: sistema?.nome || '',
        descricao: sistema?.descricao || '',
      })),
      duracaoMinutos: payload.duracao_minutos ? String(payload.duracao_minutos) : '',
      toleranciaMinutos: payload.tolerancia_minutos ? String(payload.tolerancia_minutos) : '',
      subCausas: formatarCsv(payload.sub_causas),
      corTag: payload.cor_tag || '#2563eb',
      finalidadeOperacao: payload.finalidade || '',
      segmentoMercado: payload.segmento_mercado || '',
      areaSegmento: payload.area_segmento || '',
      unidadeTipo: payload.unidade_tipo || '',
      unidadeEnderecosHibrido: normalizarLista(payload.unidade_enderecos_hibrido),
      unidadeEnderecoCliente: payload.unidade_endereco_cliente || '',
      jornadasTrabalho: normalizarLista(payload.jornadas_trabalho),
      turnoEscala: payload.turno_escala || '',
      necessitaDisponibilidade: Boolean(payload.necessita_disponibilidade),
      descricaoCliente: payload.descricao_cliente || '',
      descricaoAtividades: payload.descricao_atividades || '',
    });
  };

  const adicionarSistemaAcesso = () => {
    setFormItem((atual) => ({
      ...atual,
      sistemasAcesso: [...normalizarLista(atual.sistemasAcesso), { ...SISTEMA_ACESSO_INICIAL }],
    }));
  };

  const atualizarSistemaAcesso = (indice, campo, valor) => {
    setFormItem((atual) => ({
      ...atual,
      sistemasAcesso: normalizarLista(atual.sistemasAcesso).map((sistema, indiceAtual) =>
        indiceAtual === indice ? { ...sistema, [campo]: valor } : sistema,
      ),
    }));
  };

  const removerSistemaAcesso = (indice) => {
    setFormItem((atual) => ({
      ...atual,
      sistemasAcesso: normalizarLista(atual.sistemasAcesso).filter((_, indiceAtual) => indiceAtual !== indice),
    }));
  };

  const adicionarEnderecoHibrido = () => {
    setFormItem((atual) => ({
      ...atual,
      unidadeEnderecosHibrido: [...normalizarLista(atual.unidadeEnderecosHibrido), ''],
    }));
  };

  const atualizarEnderecoHibrido = (indice, valor) => {
    setFormItem((atual) => ({
      ...atual,
      unidadeEnderecosHibrido: normalizarLista(atual.unidadeEnderecosHibrido).map(
        (endereco, indiceAtual) => (indiceAtual === indice ? valor : endereco),
      ),
    }));
  };

  const removerEnderecoHibrido = (indice) => {
    setFormItem((atual) => ({
      ...atual,
      unidadeEnderecosHibrido: normalizarLista(atual.unidadeEnderecosHibrido).filter((_, indiceAtual) => indiceAtual !== indice),
    }));
  };

  const alternarJornadaOperacao = (valor) => {
    setFormItem((atual) => {
      const atuais = normalizarLista(atual.jornadasTrabalho);
      const jornadasTrabalho = atuais.includes(valor)
        ? atuais.filter((item) => item !== valor)
        : [...atuais, valor];
      return { ...atual, jornadasTrabalho };
    });
  };

  // Duplicar cria o clone na hora ("Cópia de ..."), com todos os campos do original, e abre o
  // clone para edição — antes só preenchia o formulário e dependia de o usuário achar o Salvar.
  const duplicarItem = async (item) => {
    if (!secaoCatalogoAtiva || !item) return;
    const ehOperacao = secaoCatalogoAtiva.tipo === 'operacoes';
    const nomesExistentes = new Set(itensCatalogo.map((atual) => String(atual.nome || '').trim().toLowerCase()));
    const base = `Cópia de ${item.nome || 'item'}`;
    let nome = base;
    for (let n = 2; nomesExistentes.has(nome.toLowerCase()); n += 1) nome = `${base} (${n})`;
    const sufixo = nome === base ? '' : `_${nome.slice(base.length).replace(/\D/g, '')}`;
    setErro('');
    setFeedback('');
    setSalvando(true);
    try {
      await criarItemConfiguracao(secaoCatalogoAtiva.tipo, {
        chave: ehOperacao ? nome.toUpperCase() : (item.chave ? `${item.chave}_copia${sufixo}` : ''),
        nome,
        descricao: item.descricao || '',
        categoria: item.categoria || '',
        payload: { ...(item.payload || {}) },
        ativo: true,
        justificativa: `Duplicação de "${item.nome || 'item'}".`,
      });
      await carregarAba(abaRenderizada);
      const atualizados = await listarCatalogoConfiguracoes();
      const secaoAtualizada = normalizarLista(atualizados?.sections).find((secao) => secao.tipo === secaoCatalogoAtiva.tipo);
      const clone = normalizarLista(secaoAtualizada?.items).find((atual) => String(atual.nome || '').trim().toLowerCase() === nome.toLowerCase());
      if (clone) editarItem(clone);
      else setFormItem(FORM_ITEM_INICIAL);
      setFeedback(`"${nome}" criada a partir de "${item.nome}". O original não foi alterado.`);
    } catch (error) {
      setErro(error?.message || 'Não foi possível duplicar.');
    } finally {
      setSalvando(false);
    }
  };

  const salvarItem = async (event) => {
    event.preventDefault();
    if (!secaoCatalogoAtiva) return;
    if (!String(formItem.nome || '').trim()) {
      setFeedback('');
      setErro(secaoCatalogoAtiva.tipo === 'operacoes' ? 'Informe o nome da operação antes de salvar.' : 'Informe o nome antes de salvar.');
      return;
    }
    setSalvando(true);
    setErro('');
    setFeedback('');
    try {
      let payload = {};
      try {
        payload = JSON.parse(formItem.payloadJson || '{}');
      } catch (error) {
        throw new Error('O payload JSON da configuração está inválido.');
      }
      payload = {
        ...payload,
        criticidade: formItem.criticidade,
        tags: dividirCsv(formItem.tags),
        aplicavel: formItem.aplicavel,
        permissoes: dividirCsv(formItem.permissoes),
      };

      if (secaoCatalogoAtiva.tipo === 'operacoes') {
        payload = {
          ...payload,
          cliente: formItem.cliente,
          modalidade: formItem.modalidadeOperacao,
          sla_atendimento: formItem.slaAtendimento,
          headcount_previsto: formItem.headcountPrevisto ? Number(formItem.headcountPrevisto) : null,
          softwares_utilizados: dividirCsv(formItem.softwaresUtilizados),
          sistemas_acesso: normalizarLista(formItem.sistemasAcesso).filter((sistema) => sistema.nome?.trim()),
          cor_tag: formItem.corTag || '#2563eb',
          finalidade: formItem.finalidadeOperacao,
          segmento_mercado: formItem.segmentoMercado,
          area_segmento: formItem.areaSegmento,
          unidade_tipo: formItem.unidadeTipo,
          unidade_enderecos_hibrido: normalizarLista(formItem.unidadeEnderecosHibrido).filter((endereco) => String(endereco || '').trim()),
          unidade_endereco_cliente: formItem.unidadeEnderecoCliente,
          jornadas_trabalho: normalizarLista(formItem.jornadasTrabalho),
          turno_escala: formItem.turnoEscala,
          necessita_disponibilidade: Boolean(formItem.necessitaDisponibilidade),
          descricao_cliente: formItem.descricaoCliente,
          descricao_atividades: formItem.descricaoAtividades,
        };
      }

      if (secaoCatalogoAtiva.tipo === 'etapas') {
        payload = {
          ...payload,
          duracao_minutos: formItem.duracaoMinutos ? Number(formItem.duracaoMinutos) : null,
          tolerancia_minutos: formItem.toleranciaMinutos ? Number(formItem.toleranciaMinutos) : null,
        };
      }

      if (secaoCatalogoAtiva.tipo === 'motivos_eliminacao') {
        payload = {
          ...payload,
          sub_causas: dividirCsv(formItem.subCausas),
        };
      }

      const data = {
        chave: secaoCatalogoAtiva.tipo === 'operacoes'
          ? String(formItem.nome || '').trim().toUpperCase()
          : formItem.chave,
        nome: formItem.nome,
        descricao: formItem.descricao,
        categoria: formItem.categoria,
        payload,
        ativo: formItem.ativo,
        justificativa: formItem.justificativa,
        ...(secaoCatalogoAtiva.tipo === 'operacoes' ? { tipo_unidade: formItem.tipoUnidade || 'operacao', modulo: formItem.modulo || 'operacao' } : {}),
      };

      if (formItem.id_item) {
        await atualizarItemConfiguracao(secaoCatalogoAtiva.tipo, formItem.id_item, data);
        setFeedback('Configuração atualizada.');
      } else {
        await criarItemConfiguracao(secaoCatalogoAtiva.tipo, data);
        setFeedback('Configuração criada.');
      }
      setFormItem(FORM_ITEM_INICIAL);
      await carregarAba(abaRenderizada);
    } catch (error) {
      setErro(error?.message || 'Não foi possível salvar a configuração.');
    } finally {
      setSalvando(false);
    }
  };

  const desativarItem = async (item) => {
    if (!secaoCatalogoAtiva) return;
    if (!window.confirm(`Arquivar ${item.nome || 'este item'}?`)) return;
    setErro('');
    setFeedback('');
    try {
      await desativarItemConfiguracao(
        secaoCatalogoAtiva.tipo,
        item.id_item,
        'Arquivamento lógico por Configurações.',
      );
      setFeedback('Configuração arquivada.');
      await carregarAba(abaRenderizada);
    } catch (error) {
      setErro(error?.message || 'Não foi possível arquivar a configuração.');
    }
  };

  // Interruptor "Operação ativa" do Editar operação: desativa (arquivamento lógico) ou reativa (o servidor só muda o status).
  const alternarAtivoOperacao = async (item, ativar) => {
    if (!item) return;
    setErro('');
    setFeedback('');
    try {
      if (ativar) {
        await atualizarItemConfiguracao('operacoes', item.id_item, {
          chave: item.chave, nome: item.nome, descricao: item.descricao || '', categoria: item.categoria || '',
          payload: item.payload || {}, ativo: true, justificativa: 'Reativação em Configurações > Operações.',
        });
        setFeedback(`Operação "${item.nome}" ativada.`);
      } else {
        if (!window.confirm(`Desativar "${item.nome || 'esta operação'}"? Ela some das novas seleções e fica somente para consulta.`)) return;
        await desativarItemConfiguracao('operacoes', item.id_item, 'Desativação em Configurações > Operações.');
        setFeedback(`Operação "${item.nome}" desativada.`);
      }
      await carregarAba(abaRenderizada);
    } catch (error) {
      setErro(error?.message || 'Não foi possível alterar o status da operação.');
    }
  };

  // Exclusão definitiva: só de operação já inativa; o servidor recusa (409) se ela tem monitorias.
  const confirmarExclusaoOperacao = async ({ justificativa } = {}) => {
    if (!operacaoExcluir) return;
    setExcluindoOperacao(true);
    setErro('');
    setFeedback('');
    try {
      await excluirItemConfiguracao('operacoes', operacaoExcluir.id_item, justificativa || 'Exclusão de operação inativa em Configurações > Operações.');
      if (String(formItem.id_item) === String(operacaoExcluir.id_item)) setFormItem(FORM_ITEM_INICIAL);
      setFeedback(`Operação "${operacaoExcluir.nome}" excluída.`);
      setOperacaoExcluir(null);
      await carregarAba(abaRenderizada);
    } catch (error) {
      setOperacaoExcluir(null);
      setErro(error?.message || 'Não foi possível excluir a operação.');
    } finally {
      setExcluindoOperacao(false);
    }
  };

  const salvarPermissoesPerfil = async () => {
    if (!perfilSelecionado) return;
    setSalvando(true);
    setErro('');
    setFeedback('');
    try {
      const resultado = await atualizarPermissoesPerfil(perfilSelecionado.id, {
        permissoes: permissoesPerfilDraft,
        justificativa: justificativaPerfil,
      });
      const ignoradasWfm = normalizarLista(resultado?.ignoradas_wfm);
      await carregarAba(abaRenderizada);
      if (ignoradasWfm.length) {
        // Gravadas, mas sem efeito: o WFM está fechado para este perfil na fase de teste (não é falha de gravação).
        setErro(`Permissões salvas, mas ${ignoradasWfm.length} de Turnos e Plantões (WFM) não ficam ativas para ${perfilSelecionado.nome}: o WFM está fechado para participantes. Libere em Tecnologia > Módulos.`);
      } else {
        setFeedback('Permissões do perfil atualizadas.');
      }
    } catch (error) {
      setErro(error?.message || 'Não foi possível salvar as permissões do perfil.');
    } finally {
      setSalvando(false);
    }
  };

  const alternarPermissao = (chave) => {
    setPermissoesPerfilDraft((atuais) => {
      const conjunto = new Set(atuais);
      if (conjunto.has(chave)) conjunto.delete(chave);
      else conjunto.add(chave);
      return Array.from(conjunto).sort();
    });
  };

  const alterarGrupoPermissoes = (itens, ativo) => {
    setPermissoesPerfilDraft((atuais) => {
      const conjunto = new Set(atuais);
      normalizarLista(itens).forEach((permissao) => {
        if (ativo) conjunto.add(permissao.chave);
        else conjunto.delete(permissao.chave);
      });
      return Array.from(conjunto).sort();
    });
  };

  const selecionarPerfilPermissoes = (idPerfil) => {
    setPerfilSelecionadoId(idPerfil);
    setPerfilComparadoId((atual) => (atual === idPerfil ? '' : atual));
  };

  const abrirUsuariosDoPerfil = () => {
    if (!perfilSelecionado) return;
    setFiltrosUsuarios((atuais) => ({ ...atuais, perfil: perfilSelecionado.id }));
    setPaginaUsuarios(1);
    setAbaAtiva('usuarios');
  };

  // O CSV sai exatamente das linhas filtradas na tela (antes o servidor devolvia os últimos
  // 500 eventos sem filtro algum, e o arquivo não batia com o que o usuário via).
  const exportarLogs = () => {
    setErro('');
    try {
      const colunas = [
        ['id_log', 'ID'], ['data_hora', 'Data/hora'], ['nome_usuario', 'Usuário'], ['email_usuario', 'E-mail'],
        ['perfil_nome', 'Perfil'], ['modulo', 'Módulo'], ['acao', 'Ação'], ['entidade', 'Entidade'],
        ['entidade_id', 'ID da entidade'], ['justificativa', 'Justificativa'], ['origem', 'Origem'], ['sucesso', 'Sucesso'],
      ];
      const celula = (valor) => {
        const texto = valor === true ? 'Sim' : valor === false ? 'Não' : String(valor ?? '');
        return /[";\n\r]/.test(texto) ? `"${texto.replace(/"/g, '""')}"` : texto;
      };
      const linhas = [
        colunas.map(([, rotulo]) => rotulo).join(';'),
        ...logsFiltrados.map((log) => colunas.map(([chave]) => celula(log[chave])).join(';')),
      ];
      const carimbo = new Date().toISOString().slice(0, 19).replace(/[-:T]/g, '');
      baixarBlob(`logs_auditoria_${carimbo}.csv`, new Blob(['﻿' + linhas.join('\r\n')], { type: 'text/csv;charset=utf-8' }));
      setFeedback(`${logsFiltrados.length} evento(s) exportado(s) com os filtros atuais.`);
    } catch (error) {
      setErro(error?.message || 'Não foi possível exportar os logs.');
    }
  };

  const usuariosFiltrados = useMemo(() => {
    const busca = normalizarBusca(filtrosUsuarios.busca);
    const status = normalizarBusca(filtrosUsuarios.status);
    const perfil = normalizarBusca(filtrosUsuarios.perfil);
    const area = normalizarBusca(filtrosUsuarios.area);
    const acesso = filtrosUsuarios.acesso;
    const agora = Date.now();
    return usuarios.filter((usuario) => {
      const texto = textoCampos(
        textoSeguro(usuario?.nome, ''),
        textoSeguro(usuario?.email, ''),
        textoSeguro(usuario?.login, ''),
        textoSeguro(usuario?.perfil_nome, ''),
        textoSeguro(usuario?.perfil, ''),
        textoSeguro(usuario?.nivel, ''),
        textoSeguro(usuario?.area, ''),
        textoSeguro(usuario?.operacao, ''),
        textoSeguro(usuario?.departamento, ''),
      );
      if (busca && !texto.includes(busca)) return false;
      if (status && normalizarBusca(textoSeguro(usuario?.status, '')) !== status) return false;
      if (perfil && normalizarBusca(textoSeguro(usuario?.perfil, '')) !== perfil) return false;
      if (area) {
        const operacoesUsuario = (Array.isArray(usuario?.operacoes) ? usuario.operacoes : []).map((item) => normalizarBusca(item));
        const textoArea = textoCampos(
          textoSeguro(usuario?.area, ''),
          textoSeguro(usuario?.operacao, ''),
          textoSeguro(usuario?.departamento, ''),
        );
        if (!operacoesUsuario.includes(area) && !textoArea.includes(area)) return false;
      }
      if (acesso === 'parado30' && situacaoUsuario(usuario).chave !== 'parado30') return false;
      if (acesso === 'sem_acesso' && usuario?.ultimo_acesso) return false;
      if (acesso === 'recentes') {
        const data = new Date(usuario?.ultimo_acesso);
        if (Number.isNaN(data.getTime()) || agora - data.getTime() > 1000 * 60 * 60 * 24 * 7) {
          return false;
        }
      }
      return true;
    });
  }, [usuarios, filtrosUsuarios]);

  const paginacaoUsuarios = useMemo(
    () => obterItensPaginados(usuariosFiltrados, paginaUsuarios, tamanhoPaginaUsuarios),
    [usuariosFiltrados, paginaUsuarios, tamanhoPaginaUsuarios],
  );
  const filtrosUsuariosAtivos = [
    filtrosUsuarios.busca,
    filtrosUsuarios.status,
    filtrosUsuarios.perfil,
    filtrosUsuarios.area,
    filtrosUsuarios.acesso,
  ].filter((valor) => String(valor || '').trim()).length;

  const limparFiltrosUsuarios = () => {
    setFiltrosUsuarios({ busca: '', status: '', perfil: '', area: '', acesso: '' });
    setPaginaUsuarios(1);
    setPainelFiltrosUsuariosAberto(false);
  };

  const usuariosPorPerfil = useMemo(() => {
    return usuarios.reduce((mapa, usuario) => {
      const id = usuario.perfil || usuario.perfil_id || '';
      if (!id) return mapa;
      mapa[id] = mapa[id] || [];
      mapa[id].push(usuario);
      return mapa;
    }, {});
  }, [usuarios]);

  const contagemUsuariosPorPerfil = useMemo(() => {
    return Object.fromEntries(
      Object.entries(usuariosPorPerfil).map(([idPerfil, usuariosPerfil]) => [idPerfil, usuariosPerfil.length]),
    );
  }, [usuariosPorPerfil]);

  const perfilMaisUsado = useMemo(() => {
    const ordenados = Object.entries(contagemUsuariosPorPerfil).sort((a, b) => b[1] - a[1]);
    const idPerfil = ordenados[0]?.[0] || '';
    return perfis.find((perfil) => perfil.id === idPerfil)?.nome || '-';
  }, [contagemUsuariosPorPerfil, perfis]);

  const usuariosPerfilSelecionado = useMemo(
    () => (perfilSelecionado ? usuariosPorPerfil[perfilSelecionado.id] || [] : []),
    [perfilSelecionado?.id, usuariosPorPerfil],
  );

  const permissoesOriginaisPerfil = useMemo(
    () => normalizarLista(perfilSelecionado?.permissoes),
    [perfilSelecionado?.id, perfilSelecionado?.permissoes],
  );

  const alteracoesPendentesPerfil = useMemo(() => {
    const originais = new Set(permissoesOriginaisPerfil);
    const rascunho = new Set(permissoesPerfilDraft);
    let total = 0;
    rascunho.forEach((chave) => {
      if (!originais.has(chave)) total += 1;
    });
    originais.forEach((chave) => {
      if (!rascunho.has(chave)) total += 1;
    });
    return total;
  }, [permissoesOriginaisPerfil, permissoesPerfilDraft]);

  const itensCatalogo = normalizarLista(secaoCatalogoAtiva?.items);
  const itensCatalogoFiltrados = useMemo(() => {
    const busca = normalizarBusca(filtrosCatalogo.busca);
    const status = filtrosCatalogo.status;
    return itensCatalogo.filter((item) => {
      const texto = textoCampos(item.nome, item.chave, item.descricao, item.categoria);
      if (busca && !texto.includes(busca)) return false;
      if (status === 'ativo' && !item.ativo) return false;
      if (status === 'inativo' && item.ativo) return false;
      if (filtrosCatalogo.tipo && (item.tipo_unidade || 'operacao') !== filtrosCatalogo.tipo) return false;
      if (filtrosCatalogo.modulo && (item.modulo || 'operacao') !== filtrosCatalogo.modulo) return false;
      return true;
    });
  }, [itensCatalogo, filtrosCatalogo]);

  const itemEmEdicao = useMemo(
    () => itensCatalogo.find((item) => String(item.id_item) === String(formItem.id_item)) || null,
    [itensCatalogo, formItem.id_item],
  );

  const logsFiltrados = useMemo(() => {
    const busca = normalizarBusca(filtrosLogs.busca);
    const modulo = normalizarBusca(filtrosLogs.modulo);
    const acao = normalizarBusca(filtrosLogs.acao);
    const usuario = normalizarBusca(filtrosLogs.usuario);
    const criticidade = normalizarBusca(filtrosLogs.criticidade);
    const statusLog = filtrosLogs.status;
    const inicioHoje = hojeSemHora().getTime();
    return logs.filter((log) => {
      const texto = textoCampos(
        log.nome_usuario,
        log.email_usuario,
        log.perfil_nome,
        log.modulo,
        log.acao,
        log.entidade,
        log.entidade_id,
        log.justificativa,
        log.origem,
      );
      if (busca && !texto.includes(busca)) return false;
      if (modulo && !normalizarBusca(log.modulo).includes(modulo)) return false;
      if (acao && !normalizarBusca(log.acao).includes(acao)) return false;
      if (usuario && !textoCampos(log.nome_usuario, log.email_usuario).includes(usuario)) return false;
      if (criticidade && normalizarBusca(inferirCriticidadeLog(log)) !== criticidade) return false;
      if (statusLog === 'sucesso' && log.sucesso === false) return false;
      if (statusLog === 'falha' && log.sucesso !== false) return false;
      if (filtrosLogs.periodo) {
        const data = new Date(log.data_hora);
        if (Number.isNaN(data.getTime())) return false;
        if (filtrosLogs.periodo === 'hoje' && data.getTime() < inicioHoje) return false;
        if (filtrosLogs.periodo === '7d' && Date.now() - data.getTime() > 1000 * 60 * 60 * 24 * 7) return false;
        if (filtrosLogs.periodo === '30d' && Date.now() - data.getTime() > 1000 * 60 * 60 * 24 * 30) return false;
      }
      return true;
    });
  }, [logs, filtrosLogs]);

  const paginacaoLogs = useMemo(
    () => obterItensPaginados(logsFiltrados, paginaLogs, 9),
    [logsFiltrados, paginaLogs],
  );

  const modulosLogs = useMemo(
    () => Array.from(new Set(logs.map((log) => log.modulo).filter(Boolean))).sort(),
    [logs],
  );

  const acoesLogs = useMemo(
    () => Array.from(new Set(logs.map((log) => log.acao).filter(Boolean))).sort(),
    [logs],
  );

  const metricasGerais = [
    {
      icon: 'group',
      label: 'Usuários ativos',
      value: contarPor(usuarios, (usuario) => normalizarBusca(usuario.status) === 'ativo'),
      helper: `${usuarios.length} cadastrados`,
      tone: 'blue',
    },
    {
      icon: 'admin_panel_settings',
      label: 'Perfis',
      value: perfis.length,
      helper: `${permissoes.length} permissões mapeadas`,
      tone: 'indigo',
    },
    {
      icon: 'rule_settings',
      label: 'Regras ativas',
      value: catalogo.reduce(
        (total, secao) => total + contarPor(secao.items, (item) => item.ativo),
        0,
      ),
      helper: `${catalogo.length} catálogos`,
      tone: 'green',
    },
    {
      icon: 'warning',
      label: 'Alertas',
      value: contarPor(logs, (log) => log.sucesso === false),
      helper: 'Falhas em auditoria',
      tone: 'yellow',
    },
  ];

  // Correções.txt item 4c: métricas do catálogo atualmente selecionado
  // (ex.: Operações), não contagens genéricas de todos os catálogos juntos —
  // só métricas com dado real por trás (ativo/inativo e atualizado_em já
  // vêm do backend; nada aqui é inventado).
  const metricasOperacoes = useMemo(() => {
    const ativos = contarPor(itensCatalogo, (item) => item.ativo);
    const arquivados = itensCatalogo.length - ativos;
    const ultimaAtualizacao = itensCatalogo.reduce((maisRecente, item) => {
      const data = item.atualizado_em || item.criado_em;
      if (!data) return maisRecente;
      return !maisRecente || new Date(data) > new Date(maisRecente) ? data : maisRecente;
    }, null);
    return [
      {
        icon: 'check_circle',
        label: 'Itens ativos',
        value: ativos,
        helper: secaoCatalogoAtiva?.label || 'Nenhum catálogo selecionado',
        tone: 'green',
      },
      {
        icon: 'archive',
        label: 'Itens arquivados',
        value: arquivados,
        helper: `${itensCatalogo.length} no total`,
        tone: 'indigo',
      },
      {
        icon: 'history',
        label: 'Última atualização',
        value: ultimaAtualizacao ? formatarDataHora(ultimaAtualizacao) : '—',
        helper: 'Item mais recente do catálogo atual',
        tone: 'blue',
      },
    ];
  }, [itensCatalogo, secaoCatalogoAtiva]);

  const renderUsuarios = () => {
    const podeCriar = controlador.possuiPermissao('usuarios.criar');
    const podeEditar = controlador.possuiPermissao('usuarios.editar');
    const podeExcluir = controlador.possuiPermissao('usuarios.excluir');
    const podeRedefinirSenha = controlador.possuiPermissao('usuarios.redefinir_senha');
    const podeBloquear = controlador.possuiPermissao('usuarios.bloquear');
    const podeDesbloquear = controlador.possuiPermissao('usuarios.desbloquear');
    const podeSalvar = formUsuario.id_usuario ? podeEditar : podeCriar;
    const totalUsuarios = usuariosFiltrados.length;
    const statusAtivo = normalizarBusca(formUsuario.status) === 'ativo';
    const statusBloqueado = normalizarBusca(formUsuario.status) === 'bloqueado';
    const acessoMicrosoft = normalizarBusca(formUsuario.provedor_autenticacao) === 'microsoft';
    const nomeDrawer = formUsuario.nome || formUsuario.email || (criandoUsuario ? 'Novo usuário' : 'Usuário');
    const linhasUsuarios = paginacaoUsuarios.itens.map((usuario) => ({
      usuario,
      idUsuario: textoSeguro(usuario.id_usuario, ''),
      selecionado: String(textoSeguro(usuario.id_usuario, '')) === String(usuarioSelecionadoId),
    }));

    const atualizarFiltroUsuario = (campo, valor) => {
      setFiltrosUsuarios((atuais) => ({ ...atuais, [campo]: valor }));
      setPaginaUsuarios(1);
    };

    // Desenho novo (DEC-072): título + "Criar usuário", filtros na faixa de cima da
    // caixa branca, tabela densa de 25 por página e janela de 600 px já editável.
    const somenteLeitura = !podeSalvar;
    const provedorAtual = normalizarBusca(formUsuario.provedor_autenticacao) || 'local';
    const situacaoDoForm = situacaoUsuario(formUsuario);
    const operacoesDoUsuario = (usuario) => {
      const lista = Array.isArray(usuario?.operacoes) ? usuario.operacoes : [];
      if (!lista.length) return '—';
      return lista.map((chave) => operacoesDisponiveis.find((op) => (op.chave || op.nome) === chave)?.nome || chave).join(' · ');
    };
    const menuLinha = (usuario) => {
      const status = normalizarBusca(usuario.status);
      return [
        { label: 'Abrir', icon: 'pencil-simple', onClick: () => selecionarUsuario(usuario) },
        status === 'bloqueado'
          ? (podeDesbloquear ? { label: 'Desbloquear', icon: 'lock-open', onClick: () => alterarStatus(usuario, 'desbloquear') } : null)
          : (podeBloquear ? { label: 'Bloquear', icon: 'lock', onClick: () => alterarStatus(usuario, 'bloquear') } : null),
        status === 'ativo' && podeEditar ? { label: 'Desativar', icon: 'prohibit', perigo: true, onClick: () => desativarUsuario(usuario) } : null,
      ];
    };
    const acoesExtras = [
      { label: 'Cadastro em massa', icon: 'tray-arrow-up', disabled: !podeCriar, onClick: () => setCadastrandoEmMassa(true) },
      areaAtiva(AREA_PROCESSOS) ? { label: 'Criar usuário rápido', icon: 'user-plus', disabled: !podeCriar, onClick: abrirCriacaoUsuarioRapido } : null,
      ehAdministrador ? { label: 'Transferir supervisão', icon: 'arrows-left-right', onClick: () => setTransferindoSupervisao(true) } : null,
      ehAdministrador ? { label: 'Transferir de operação', icon: 'arrow-right', onClick: () => setTransferindoOperacao(true) } : null,
    ];
    const situacaoFiltro = filtrosUsuarios.acesso === 'parado30' ? 'parado30' : normalizarBusca(filtrosUsuarios.status);
    const mudarSituacaoFiltro = (valor) => {
      setFiltrosUsuarios((atuais) => ({
        ...atuais,
        status: valor && valor !== 'parado30' ? valor.charAt(0).toUpperCase() + valor.slice(1) : '',
        acesso: valor === 'parado30' ? 'parado30' : '',
      }));
      setPaginaUsuarios(1);
    };
    const { paginaAtual, totalPaginas, totalItens } = paginacaoUsuarios;
    const primeiroItem = totalItens ? (paginaAtual - 1) * tamanhoPaginaUsuarios + 1 : 0;
    const ultimoItem = Math.min(paginaAtual * tamanhoPaginaUsuarios, totalItens);
    const quandoCriado = formUsuario.criado_em ? formatarAcessoCurto(formUsuario.criado_em) : '';

    return html`
      <main class="c-pagina c-conteudo c-usuarios">
        <div class="c-cab-linha">
          <h1>Usuários</h1>
          <div class="c-cab-dir">
            <button type="button" class="c-botao c-botao--principal c-botao--compacto" disabled=${!podeCriar || null} onClick=${iniciarNovoUsuario}>
              <${Ic} nome="plus" />Criar usuário
            </button>
            <${MenuAcoes} rotulo="Mais ações de usuários" acoes=${acoesExtras} classeBotao="c-botao c-botao--secundario c-botao--icone c-botao--compacto" />
          </div>
        </div>

        ${erro && !drawerUsuarioAberto ? html`<${Faixa} tom="perigo" icone="warning-octagon">${erro}<//>` : null}
        ${feedback ? html`<${Faixa} tom="sucesso" icone="check-circle">${feedback}<//>` : null}

        ${controlador.possuiPermissao('usuarios.alterar_email') && solicitacoesEmailPendentes.length > 0
      ? html`
              <div class="c-tabela-caixa">
                <div class="c-filtros c-filtros--suave"><strong class="c-usuarios-pedidos">Pedidos de troca de e-mail · ${solicitacoesEmailPendentes.length}</strong></div>
                <table class="c-tabela c-tabela--justa">
                  <tbody>
                    ${solicitacoesEmailPendentes.map((solicitacao) => html`
                      <tr key=${solicitacao.id}>
                        <td class="c-forte">${solicitacao.nome_usuario || solicitacao.login_usuario || 'Usuário'}</td>
                        <td class="c-secundario">${solicitacao.email_atual || '—'}</td>
                        <td>${solicitacao.email_novo}</td>
                        <td class="c-estica"></td>
                        <td class="c-acoes c-usuarios-decidir">
                          <button type="button" class="c-botao c-botao--secundario c-botao--compacto" disabled=${decidindoSolicitacaoEmailId === String(solicitacao.id) || null} onClick=${() => rejeitarSolicitacaoEmailAmbiente(solicitacao.id)}>Recusar</button>
                          <button type="button" class="c-botao c-botao--principal c-botao--compacto" disabled=${decidindoSolicitacaoEmailId === String(solicitacao.id) || null} onClick=${() => aprovarSolicitacaoEmailAmbiente(solicitacao.id)}>Aprovar</button>
                        </td>
                      </tr>
                    `)}
                  </tbody>
                </table>
              </div>
            `
      : null}

        <div class="c-tabela-caixa">
          <div class="c-filtros c-filtros--suave">
            <div class="c-com-icone c-com-icone--compacta c-busca">
              <${Ic} nome="magnifying-glass" />
              <input
                class="c-entrada c-entrada--compacta"
                type="search"
                placeholder="Nome ou e-mail"
                aria-label="Buscar por nome ou e-mail"
                value=${filtrosUsuarios.busca}
                onInput=${(event) => atualizarFiltroUsuario('busca', event.target.value)}
              />
            </div>
            <select class="c-entrada c-entrada--compacta" aria-label="Perfil" value=${filtrosUsuarios.perfil} onChange=${(event) => atualizarFiltroUsuario('perfil', event.target.value)}>
              <option value="">Perfil: todos</option>
              ${perfisVisiveis.map((perfil) => html`<option key=${perfil.id} value=${perfil.id}>${perfil.nome}</option>`)}
            </select>
            <select class="c-entrada c-entrada--compacta" aria-label="Operação" value=${filtrosUsuarios.area} onChange=${(event) => atualizarFiltroUsuario('area', event.target.value)}>
              <option value="">Operação: todas</option>
              ${operacoesDisponiveis.map((operacao) => html`<option key=${operacao.id_item} value=${operacao.chave || operacao.nome}>${operacao.nome}</option>`)}
            </select>
            <select class="c-entrada c-entrada--compacta" aria-label="Situação" value=${situacaoFiltro} onChange=${(event) => mudarSituacaoFiltro(event.target.value)}>
              <option value="">Situação: todas</option>
              <option value="ativo">Ativos</option>
              <option value="inativo">Inativos</option>
              <option value="bloqueado">Bloqueados</option>
              <option value="parado30">Sem acesso há 30 dias</option>
            </select>
            ${filtrosUsuariosAtivos
      ? html`<button type="button" class="c-botao c-botao--texto c-botao--compacto" onClick=${limparFiltrosUsuarios}>Limpar</button>`
      : null}
          </div>

          ${linhasUsuarios.length
      ? html`
                <table class="c-tabela c-tabela--justa c-usuarios-tabela">
                  <thead>
                    <tr>
                      <th class="c-col-nome">Nome</th>
                      <th>E-mail</th>
                      <th>Perfil</th>
                      <th>Operação</th>
                      <th>Entrada</th>
                      <th>Último acesso</th>
                      <th class="c-estica">Situação</th>
                      <th class="c-acoes"><span class="c-oculto">Ações</span></th>
                    </tr>
                  </thead>
                  <tbody>
                    ${linhasUsuarios.map(({ usuario, idUsuario }) => {
        const situacao = situacaoUsuario(usuario);
        return html`
                        <tr
                          key=${idUsuario || textoSeguro(usuario.email, textoSeguro(usuario.login, 'usuario'))}
                          class="c-clicavel"
                          tabIndex="0"
                          aria-label=${`Abrir ${textoSeguro(usuario.nome, 'usuário')}`}
                          onClick=${(event) => { if (!event.target.closest('.c-acoes')) selecionarUsuario(usuario); }}
                          onKeyDown=${(event) => {
          if ((event.key === 'Enter' || event.key === ' ') && event.target === event.currentTarget) {
            event.preventDefault();
            selecionarUsuario(usuario);
          }
        }}
                        >
                          <td class="c-forte">${textoSeguro([usuario.nome, usuario.sobrenome].filter(Boolean).join(' '))}</td>
                          <td class="c-secundario">${textoSeguro(usuario.email, textoSeguro(usuario.login))}</td>
                          <td>${textoSeguro(usuario.perfil_nome, textoSeguro(usuario.perfil))}</td>
                          <td>${operacoesDoUsuario(usuario)}</td>
                          <td class="c-secundario">${rotuloEntrada(usuario.provedor_autenticacao)}</td>
                          <td>${usuario.ultimo_acesso ? formatarAcessoCurto(usuario.ultimo_acesso) : html`<span class="c-secundario">nunca</span>`}</td>
                          <td><${Selo} tom=${situacao.tom} icone=${situacao.icone}>${situacao.rotulo}<//></td>
                          <td class="c-acoes"><${MenuAcoes} acoes=${menuLinha(usuario)} /></td>
                        </tr>
                      `;
      })}
                  </tbody>
                </table>
                <div class="c-legenda">
                  <span>${primeiroItem}–${ultimoItem} de ${totalItens}</span>
                  ${totalPaginas > 1
        ? html`<span class="c-usuarios-paginas">
                        <button type="button" class="c-botao c-botao--texto c-botao--icone c-botao--compacto" aria-label="Página anterior" title="Página anterior" disabled=${paginaAtual <= 1 || null} onClick=${() => setPaginaUsuarios(paginaAtual - 1)}><${Ic} nome="caret-left" /></button>
                        <button type="button" class="c-botao c-botao--texto c-botao--icone c-botao--compacto" aria-label="Próxima página" title="Próxima página" disabled=${paginaAtual >= totalPaginas || null} onClick=${() => setPaginaUsuarios(paginaAtual + 1)}><${Ic} nome="caret-right" /></button>
                      </span>`
        : null}
                </div>
              `
      : html`<${Estado}
                icone="users"
                titulo=${filtrosUsuariosAtivos ? 'Nenhum usuário com esses filtros' : 'Nenhum usuário ainda'}
                rotuloAcao=${filtrosUsuariosAtivos ? 'Limpar filtros' : (podeCriar ? 'Criar usuário' : '')}
                aoAcao=${filtrosUsuariosAtivos ? limparFiltrosUsuarios : iniciarNovoUsuario}
              />`}
        </div>

        ${drawerUsuarioAberto
      ? html`
              <div class="c-fundo-janela c-ds" onMouseDown=${(event) => { if (event.target === event.currentTarget && !salvando) fecharDrawerUsuario(); }}>
                <form class="c-janela c-janela-usuario" role="dialog" aria-modal="true" aria-label=${criandoUsuario ? 'Criar usuário' : `Editar ${nomeDrawer}`} noValidate onSubmit=${salvarUsuario}>
                  <div class="c-janela-cab">
                    <h2>
                      ${criandoUsuario ? 'Criar usuário' : [formUsuario.nome, formUsuario.sobrenome].filter(Boolean).join(' ') || nomeDrawer}
                      ${!criandoUsuario
          ? html`<small>
                            ${formUsuario.ultimo_acesso ? `Último acesso ${formatarAcessoCurto(formUsuario.ultimo_acesso)}` : 'Nunca entrou'}
                            ${quandoCriado ? ` · criado ${quandoCriado}${formUsuario.criado_por ? ` por ${formUsuario.criado_por}` : ''}` : ''}
                          </small>`
          : null}
                    </h2>
                    <button type="button" class="c-botao c-botao--texto c-botao--icone c-janela-fechar" aria-label="Fechar" title="Fechar" onClick=${fecharDrawerUsuario}><${Ic} nome="x" /></button>
                  </div>
                  <div class="c-janela-corpo">
                    <fieldset class="c-form c-usuario-form" style=${{ '--colunas': 2 }} disabled=${somenteLeitura || null}>
                      <${Campo} rotulo="Nome">
                        <input class="c-entrada" required value=${formUsuario.nome} onInput=${(event) => setFormUsuario({ ...formUsuario, nome: event.target.value })} />
                      <//>
                      <${Campo} rotulo="Sobrenome" opcional=${true}>
                        <input class="c-entrada" value=${formUsuario.sobrenome} onInput=${(event) => setFormUsuario({ ...formUsuario, sobrenome: event.target.value })} />
                      <//>
                      <${Campo} rotulo="E-mail">
                        <input class="c-entrada" type="email" required value=${formUsuario.email} onInput=${(event) => setFormUsuario({ ...formUsuario, email: event.target.value })} />
                      <//>
                      <${Campo} rotulo="Login" opcional=${true}>
                        <input class="c-entrada" placeholder="Usa o e-mail" value=${formUsuario.login} onInput=${(event) => setFormUsuario({ ...formUsuario, login: event.target.value })} />
                      <//>
                      <${Campo} rotulo="Perfil">
                        <select class="c-entrada" required value=${formUsuario.perfil} onChange=${(event) => setFormUsuario({ ...formUsuario, perfil: event.target.value })}>
                          ${perfis
          .filter((perfil) => !perfil.oculto || perfil.id === formUsuario.perfil)
          .map((perfil) => html`<option key=${perfil.id} value=${perfil.id}>${perfil.nome}</option>`)}
                        </select>
                      <//>
                      <${Campo} rotulo="Cargo" opcional=${true}>
                        <input class="c-entrada" placeholder="Ex.: Supervisora de atendimento" value=${formUsuario.cargo} onInput=${(event) => setFormUsuario({ ...formUsuario, cargo: event.target.value })} />
                      <//>
                      <div class="c-campo c-cheio c-usuario-vinculos">
                        <${CamposVinculosMonitoria}
                          perfil=${formUsuario.perfil}
                          idUsuario=${criandoUsuario ? '' : formUsuario.id_usuario}
                          operacoes=${Array.isArray(formUsuario.operacoes) ? formUsuario.operacoes : []}
                          setOperacoes=${(lista) => setFormUsuario((atual) => ({ ...atual, operacoes: lista }))}
                          operacoesDisponiveis=${operacoesDisponiveis}
                          vinculos=${vinculosMon}
                          setVinculos=${setVinculosMon}
                          bloqueado=${somenteLeitura}
                        />
                      </div>
                      <div class="c-campo c-cheio">
                        <${BlocoModulos}
                          modo="pessoa"
                          itens=${modulosUsuario.itens}
                          valores=${modulosUsuario.valores}
                          aoMudar=${(valores) => setModulosUsuario((atual) => ({ ...atual, valores }))}
                          desabilitado=${somenteLeitura}
                          nomePerfil=${(perfis.find((p) => p.id === formUsuario.perfil) || {}).nome || formUsuario.perfil}
                          carregando=${modulosUsuario.carregando}
                          erro=${modulosUsuario.erro}
                        />
                      </div>
                      <div class="c-campo">
                        <span class="c-rotulo">Entrada</span>
                        <${Segmento}
                          rotulo="Tipo de acesso"
                          valor=${provedorAtual}
                          opcoes=${[['microsoft', 'Microsoft'], ['local', 'Senha'], ['ambos', 'Os dois']]}
                          aoMudar=${(valor) => setFormUsuario({ ...formUsuario, provedor_autenticacao: valor, senha: valor === 'microsoft' ? '' : formUsuario.senha })}
                        />
                        <span class="c-ajuda">${provedorAtual === 'microsoft'
            ? 'Entra só pelo botão da Microsoft. Sem senha no Conecta.'
            : provedorAtual === 'ambos'
              ? 'Pode entrar com login e senha ou pela Microsoft.'
              : 'Entra só com login e senha. Troca a senha no 1º acesso.'}</span>
                      </div>
                      <div class="c-campo">
                        <span class="c-rotulo">Situação</span>
                        ${normalizarBusca(formUsuario.status) === 'bloqueado'
            ? html`<span><${Selo} tom="perigo" icone="lock">Bloqueado<//></span>`
            : html`<label class="c-interruptor">
                              <input type="checkbox" role="switch" checked=${statusAtivo} onChange=${() => setFormUsuario({ ...formUsuario, status: statusAtivo ? 'Inativo' : 'Ativo' })} />
                              ${statusAtivo ? 'Ativo' : 'Inativo'}
                            </label>`}
                        ${!criandoUsuario && situacaoDoForm.chave === 'parado30' ? html`<span class="c-ajuda">Sem acesso há 30 dias ou mais.</span>` : null}
                      </div>
                      ${!acessoMicrosoft && (criandoUsuario || podeRedefinirSenha)
            ? html`
                            <${Campo}
                              rotulo=${criandoUsuario ? 'Senha inicial' : 'Nova senha'}
                              opcional=${!criandoUsuario}
                              ajuda=${criandoUsuario ? '' : (formUsuario.possui_senha ? 'Deixe em branco para manter a senha atual.' : 'Ainda não tem senha no Conecta.')}
                              cheio=${true}
                            >
                              <input class="c-entrada" type="password" autocomplete="new-password" required=${criandoUsuario} value=${formUsuario.senha} onInput=${(event) => setFormUsuario({ ...formUsuario, senha: event.target.value })} />
                            <//>
                          `
            : null}
                      <${Campo} rotulo="Motivo da alteração" ajuda="Fica no Registro de alterações." cheio=${true} opcional=${criandoUsuario}>
                        <input class="c-entrada" placeholder="Ex.: mudou de operação" value=${formUsuario.justificativa} onInput=${(event) => setFormUsuario({ ...formUsuario, justificativa: event.target.value })} />
                      <//>
                    </fieldset>
                    ${erro ? html`<div class="c-faixa c-faixa--perigo c-usuario-erro" role="alert"><${Ic} nome="warning" /><div class="c-faixa-txt"><p>${erro}</p></div></div>` : null}
                  </div>
                  <div class="c-janela-rodape">
                    ${formUsuario.id_usuario
            ? html`<div class="c-esq">
                          ${statusBloqueado
                ? (podeDesbloquear ? html`<button type="button" class="c-botao c-botao--texto c-botao--compacto" onClick=${() => alterarStatus(formUsuario, 'desbloquear')}><${Ic} nome="lock-open" />Desbloquear</button>` : null)
                : (podeBloquear ? html`<button type="button" class="c-botao c-botao--texto c-botao--compacto" onClick=${() => alterarStatus(formUsuario, 'bloquear')}><${Ic} nome="lock" />Bloquear</button>` : null)}
                          ${podeRedefinirSenha ? html`<button type="button" class="c-botao c-botao--texto c-botao--compacto" onClick=${() => redefinirMfa(formUsuario)}>Redefinir MFA</button>` : null}
                          ${podeExcluir
                ? (confirmandoExclusaoUsuario
                  ? html`<span class="c-usuario-excluir">
                                  <span>Excluir de vez?</span>
                                  <button type="button" class="c-botao c-botao--texto c-botao--compacto" disabled=${salvando || null} onClick=${() => setConfirmandoExclusaoUsuario(false)}>Não</button>
                                  <button type="button" class="c-botao c-botao--perigo c-botao--compacto" disabled=${salvando || null} onClick=${excluirUsuarioSelecionado}>Sim, excluir</button>
                                </span>`
                  : html`<button type="button" class="c-botao c-botao--texto c-botao--compacto c-usuario-excluir-btn" disabled=${salvando || null} onClick=${() => setConfirmandoExclusaoUsuario(true)}>Excluir</button>`)
                : null}
                        </div>`
            : null}
                    <button type="button" class="c-botao c-botao--secundario" disabled=${salvando || null} onClick=${fecharDrawerUsuario}>Cancelar</button>
                    <button type="submit" class="c-botao c-botao--principal" aria-busy=${salvando ? 'true' : null} disabled=${salvando || somenteLeitura || null}>${salvando ? 'Salvando…' : criandoUsuario ? 'Criar usuário' : 'Salvar'}</button>
                  </div>
                </form>
              </div>
            `
      : null}

        <${ModalPadrao}
          aberto=${drawerUsuarioRapidoAberto}
          titulo="Criar usuário rápido"
          subtitulo="Login para um candidato aprovado fazer treinamento. A atribuição do treinamento fica com a Gestão de Treinamentos."
          onClose=${fecharUsuarioRapido}
        >
          <form class="users-drawer-form" onSubmit=${salvarUsuarioRapido}>
            <div class="users-drawer-body">
              ${erroUsuarioRapido ? html`<div class="alert alert-danger c24-feedback">${erroUsuarioRapido}</div>` : null}

              <div class="rh-filter-field">
                <label>Candidatos aprovados</label>
                <input
                  type="search"
                  class="form-control"
                  placeholder="Buscar candidato aprovado por nome ou e-mail..."
                  value=${buscaCandidatoRapido}
                  onInput=${(event) => setBuscaCandidatoRapido(event.target.value)}
                />
              </div>
              ${carregandoCandidatosAprovados
        ? html`<p class="text-muted">Carregando candidatos aprovados...</p>`
        : candidatosAprovadosFiltrados.length
          ? html`
                    <ul class="quick-user-candidate-list">
                      ${candidatosAprovadosFiltrados.slice(0, 20).map((candidato) => html`
                        <li key=${candidato.id_registro || candidato.id_teste}>
                          <button
                            type="button"
                            class="quick-user-candidate-item"
                            onClick=${() => selecionarCandidatoAprovadoRapido(candidato)}
                          >
                            <span class="quick-user-candidate-name">${candidato.nome_candidato || candidato.nome || '-'}</span>
                            <span class="quick-user-candidate-email">${candidato.email || 'sem e-mail'}</span>
                          </button>
                        </li>
                      `)}
                    </ul>
                  `
          : html`<p class="text-muted">Nenhum candidato aprovado encontrado.</p>`}

              <div class="rh-filter-field" style=${{ marginTop: '8px' }}>
                <label>Nome</label>
                <input
                  class="form-control"
                  value=${formUsuarioRapido.nome}
                  onInput=${(event) => setFormUsuarioRapido({ ...formUsuarioRapido, nome: event.target.value })}
                  required
                />
              </div>
              <div class="rh-filter-field">
                <label>E-mail</label>
                <input
                  type="email"
                  class="form-control"
                  value=${formUsuarioRapido.email}
                  onInput=${(event) => setFormUsuarioRapido({ ...formUsuarioRapido, email: event.target.value })}
                  required
                />
              </div>
              <div class="rh-filter-field">
                <label>Senha</label>
                <input
                  type="password"
                  class="form-control"
                  value=${formUsuarioRapido.senha}
                  onInput=${(event) => setFormUsuarioRapido({ ...formUsuarioRapido, senha: event.target.value })}
                  required
                />
              </div>
            </div>

            <footer class="rh-modal-footer">
              <button type="button" class="btn btn-outline-secondary" disabled=${salvandoUsuarioRapido} onClick=${fecharUsuarioRapido}>
                Cancelar
              </button>
              <button type="submit" class="btn btn-primary" disabled=${salvandoUsuarioRapido}>
                ${salvandoUsuarioRapido ? 'Criando...' : 'Criar usuário'}
              </button>
            </footer>
          </form>
        </${ModalPadrao}>
      </main>
    `;
  };

  const renderPerfis = () => {
    const podeEditarPerfis = controlador.possuiPermissao('configuracoes.editar');
    // Módulos que o perfil abre: só as permissões marcadas como `abre_modulo` (regra do módulo visível), com o rascunho atual.
    const modulosQueOPerfilAbre = ORDEM_MODULOS_PERMISSAO.filter((modulo) =>
      modulo !== 'core' && permissoes.some((permissao) => permissao.abre_modulo && permissao.modulo_dono === modulo && permissoesPerfilDraft.includes(permissao.chave)));
    const moverPermissaoDeModulo = async (chave, modulo) => {
      setErro('');
      try {
        await definirModuloDaPermissao(chave, modulo);
        setPermissoes((atuais) => atuais.map((permissao) => (permissao.chave === chave ? { ...permissao, modulo_dono: modulo } : permissao)));
        setFeedback(`Permissão ${chave} movida para o módulo ${NOME_MODULO_PERMISSAO[modulo] || modulo}.`);
      } catch (error) {
        setErro(error?.message || 'Não foi possível mover a permissão de módulo.');
      }
    };
    if (!perfis.length) return html`<${EmptyPanel} icon="groups" title="Sem perfis" text="Nenhum perfil foi retornado pelo backend." />`;
    return html`
      <${PerfisPermissoes}
        perfis=${perfisVisiveis}
        permissoes=${permissoes}
        ordemModulos=${ORDEM_MODULOS_PERMISSAO}
        nomesModulos=${NOME_MODULO_PERMISSAO}
        perfilId=${perfilSelecionado?.id || ''}
        aoSelecionarPerfil=${selecionarPerfilPermissoes}
        draft=${permissoesPerfilDraft}
        desbloqueado=${perfisDesbloqueados}
        podeEditar=${podeEditarPerfis}
        aoDesbloquear=${() => setPerfisDesbloqueados((atual) => !atual)}
        aoAlternar=${alternarPermissao}
        aoGrupo=${alterarGrupoPermissoes}
        contagemUsuarios=${contagemUsuariosPorPerfil}
        usuariosCarregados=${usuarios.length > 0}
        aoVerUsuarios=${abrirUsuariosDoPerfil}
        pendentes=${alteracoesPendentesPerfil}
        salvando=${salvando}
        aoSalvar=${salvarPermissoesPerfil}
        aoRestaurar=${() => setPermissoesPerfilDraft(permissoesOriginaisPerfil)}
        justificativa=${justificativaPerfil}
        aoJustificativa=${setJustificativaPerfil}
        podeMover=${perfisDesbloqueados && podeEditarPerfis}
        aoMover=${moverPermissaoDeModulo}
        wfmFechado=${!!perfilSelecionado?.wfm_fechado}
        avisos=${html`${erro ? html`<${Faixa} tom="perigo" icone="warning-octagon">${erro}<//>` : null}${feedback ? html`<${Faixa} tom="sucesso" icone="check-circle">${feedback}<//>` : null}`}
        telaInicial=${perfilSelecionado ? html`<${PainelTelaInicialPerfil} perfil=${perfilSelecionado} permissoes=${permissoesPerfilDraft} podeEditar=${podeEditarPerfis && perfisDesbloqueados} />` : null}
      />
    `;
  };

  const renderCatalogos = () => html`
    <div class="settings-admin-shell">
      <${StatGrid} items=${metricasOperacoes} />

      ${tipoCatalogo === 'operacoes'
      ? html`
          <section class="c24-card settings-rule-form-card">
            <header class="c24-card-header compact">
              <div>
                <span class="c24-eyebrow">Endereço principal</span>
                <h3>Endereço principal da empresa</h3>
              </div>
              ${(controlador.possuiPermissao('configuracoes.editar') || controlador.possuiPermissao('operacoes.editar')) && !editandoEndereco
          ? html`
                    <button type="button" class="btn btn-outline-secondary btn-sm" onClick=${() => setEditandoEndereco(true)}>
                      <${Icone} name="edit" /> ${enderecoPrincipalItem ? 'Editar' : 'Cadastrar'}
                    </button>
                  `
          : null}
            </header>
            ${editandoEndereco
          ? html`
                  <form class="settings-endereco-form" onSubmit=${salvarEnderecoPrincipal}>
                    <label class="is-wide">
                      <span>Rua/Avenida</span>
                      <input class="form-control" value=${formEndereco.rua} onInput=${(event) => setFormEndereco({ ...formEndereco, rua: event.target.value })} />
                    </label>
                    <label class="endereco-numero">
                      <span>Número</span>
                      <input class="form-control" value=${formEndereco.numero} onInput=${(event) => setFormEndereco({ ...formEndereco, numero: event.target.value })} />
                    </label>
                    <label>
                      <span>Complemento</span>
                      <input class="form-control" value=${formEndereco.complemento} onInput=${(event) => setFormEndereco({ ...formEndereco, complemento: event.target.value })} />
                    </label>
                    <label>
                      <span>Bairro</span>
                      <input class="form-control" value=${formEndereco.bairro} onInput=${(event) => setFormEndereco({ ...formEndereco, bairro: event.target.value })} />
                    </label>
                    <label>
                      <span>Cidade</span>
                      <input class="form-control" value=${formEndereco.cidade} onInput=${(event) => setFormEndereco({ ...formEndereco, cidade: event.target.value })} />
                    </label>
                    <label class="endereco-uf">
                      <span>UF</span>
                      <input class="form-control" maxlength="2" value=${formEndereco.uf} onInput=${(event) => setFormEndereco({ ...formEndereco, uf: event.target.value.toUpperCase() })} />
                    </label>
                    <label class="endereco-cep">
                      <span>CEP</span>
                      <input class="form-control" value=${formEndereco.cep} onInput=${(event) => setFormEndereco({ ...formEndereco, cep: event.target.value })} />
                    </label>
                    <footer class="settings-form-footer">
                      <button type="button" class="btn btn-outline-secondary" onClick=${() => setEditandoEndereco(false)}>Cancelar</button>
                      <button type="submit" class="btn btn-primary" disabled=${salvandoEndereco}>
                        ${salvandoEndereco ? 'Salvando...' : 'Salvar endereço'}
                      </button>
                    </footer>
                  </form>
                `
          : html`
                  <p class="text-muted mb-0">
                    ${enderecoPrincipalItem
              ? `${formEndereco.rua}${formEndereco.numero ? `, ${formEndereco.numero}` : ''} — ${formEndereco.bairro || ''} ${formEndereco.cidade || ''}${formEndereco.uf ? `/${formEndereco.uf}` : ''}${formEndereco.cep ? ` — CEP ${formEndereco.cep}` : ''}`
              : 'Nenhum endereço principal cadastrado ainda.'}
                  </p>
                `}
          </section>
        `
      : null}

      <div class="settings-catalog-workspace settings-catalog-workspace--single">
        <section class=${`c24-card settings-rule-form-card ${secaoCatalogoAtiva?.tipo === 'operacoes' ? 'settings-rule-form-card--operacoes' : ''}`.trim()}>
          <header class="c24-card-header">
            <div>
              <span class="c24-eyebrow">${secaoCatalogoAtiva?.label || 'Catálogo'}</span>
              <h3>${secaoCatalogoAtiva?.tipo === 'operacoes' ? (formItem.id_item ? 'Editar operação' : 'Nova operação') : (formItem.id_item ? 'Editar regra' : 'Nova regra')}</h3>
              <p>
                ${secaoCatalogoAtiva?.tipo === 'operacoes'
      ? 'Preencha os dados desta operação — eles passam a valer em Processos, Provas e Treinamentos.'
      : 'Campos principais ficam no topo; o JSON avançado preserva integrações existentes.'}
              </p>
            </div>
            <div class="settings-card-actions">
              ${itemEmEdicao
      ? html`
                    <button type="button" class="btn btn-outline-secondary btn-sm" onClick=${() => duplicarItem(itemEmEdicao)}>
                      <${Icone} name="content_copy" /> Duplicar
                    </button>
                    <button type="button" class="btn btn-outline-danger btn-sm" onClick=${() => desativarItem(itemEmEdicao)}>
                      <${Icone} name="archive" /> Arquivar
                    </button>
                  `
      : null}
            </div>
          </header>
          ${secaoCatalogoAtiva?.tipo === 'operacoes'
      ? html`
                <div class="cfg-subabas" role="tablist" aria-label="Seções da operação">
                  ${[['cadastro', 'Cadastro', 'edit_note'], ['ambiente', 'Configurar ambiente', 'tune']].filter(([id]) => id !== 'ambiente' || controlador.possuiPermissao('configuracoes.editar')).map(([id, rotulo, icone]) => html`
                    <button key=${id} type="button" role="tab" aria-selected=${abaOperacao === id} class=${`cfg-subaba ${abaOperacao === id ? 'is-active' : ''}`} onClick=${() => setAbaOperacao(id)}>
                      <${Icone} name=${icone} /> ${rotulo}
                    </button>`)}
                </div>`
      : null}
          ${secaoCatalogoAtiva?.tipo === 'operacoes' && abaOperacao === 'ambiente' && controlador.possuiPermissao('configuracoes.editar')
      ? html`<${AbaAmbienteOperacao}
                chave=${formItem.id_item ? (formItem.chave || String(formItem.nome || '').toUpperCase()) : ''}
                nome=${formItem.nome}
                podeEditar=${controlador.possuiPermissao('configuracoes.editar')}
                podeEditarOrganizacao=${controlador.possuiPermissao('monitoria.equipes')}
              podeIdentidade=${ehAdministrador && controlador.possuiPermissao('monitoria.configurar')}
                onFeedback=${(mensagem) => { setErro(''); setFeedback(mensagem); }}
                onErro=${(mensagem) => { setFeedback(''); setErro(mensagem); }}
              />
              ${erro ? html`<div class="alert alert-danger c24-feedback mt-3 mb-0" role="alert">${erro}</div>` : null}
              ${feedback ? html`<div class="alert alert-success c24-feedback mt-3 mb-0" role="status">${feedback}</div>` : null}`
      : html`
          <form class="c24-form-grid settings-rule-form" noValidate onSubmit=${salvarItem}>
            <${secaoCatalogoAtiva?.tipo === 'operacoes' ? 'details' : 'div'} class=${`settings-form-section ${secaoCatalogoAtiva?.tipo === 'operacoes' ? 'settings-form-accordion' : ''}`.trim()} open=${secaoCatalogoAtiva?.tipo === 'operacoes' ? true : undefined}>
            ${secaoCatalogoAtiva?.tipo === 'operacoes'
      ? html`<summary class="settings-form-section-title">Identificação</summary>`
      : html`<h4 class="settings-form-section-title">Identificação</h4>`}
            <label>
              <span>Nome</span>
              <input
                class="form-control"
                required
                value=${formItem.nome}
                onInput=${(event) => setFormItem({ ...formItem, nome: event.target.value })}
              />
            </label>
            ${secaoCatalogoAtiva?.tipo === 'operacoes'
      ? html`
                  <label>
                    <span>Chave/Tag (automática)</span>
                    <input class="form-control" disabled value=${String(formItem.nome || '').toUpperCase() || '—'} />
                    
                  </label>
                  <label>
                    <span>Cor da tag</span>
                    <input
                      type="color"
                      class="form-control form-control-color"
                      value=${formItem.corTag || '#2563eb'}
                      onInput=${(event) => setFormItem({ ...formItem, corTag: event.target.value })}
                    />
                  </label>
                `
      : html`
                  <label>
                    <span>Chave</span>
                    <input
                      class="form-control"
                      value=${formItem.chave}
                      onInput=${(event) => setFormItem({ ...formItem, chave: event.target.value })}
                    />
                  </label>
                `}
            <label>
              <span>${secaoCatalogoAtiva?.tipo === 'operacoes' ? 'Tipo de operação' : 'Categoria'}</span>
              ${secaoCatalogoAtiva?.tipo === 'operacoes'
      ? html`
                    <select
                      class="form-select"
                      value=${formItem.categoria}
                      onChange=${(event) => setFormItem({ ...formItem, categoria: event.target.value })}
                    >
                      <option value="">Selecione</option>
                      ${TIPOS_OPERACAO.map((tipo) => html`<option key=${tipo} value=${tipo}>${tipo}</option>`)}
                      ${formItem.categoria && !TIPOS_OPERACAO.includes(formItem.categoria)
          ? html`<option value=${formItem.categoria}>${formItem.categoria} (legado)</option>`
          : null}
                    </select>
                  `
      : html`
                    <input
                      class="form-control"
                      value=${formItem.categoria}
                      onInput=${(event) => setFormItem({ ...formItem, categoria: event.target.value })}
                    />
                  `}
            </label>
            <label>
              <span>Criticidade</span>
              <select
                class="form-select"
                value=${formItem.criticidade}
                onChange=${(event) => setFormItem({ ...formItem, criticidade: event.target.value })}
              >
                <option value="operacional">Operacional</option>
                <option value="atencao">Atenção</option>
                <option value="critica">Crítica</option>
              </select>
            </label>
            <label class="is-wide">
              <span>${secaoCatalogoAtiva?.tipo === 'operacoes' ? 'Visão geral e como funciona' : 'Descrição'}</span>
              <textarea
                class="form-control"
                rows=${secaoCatalogoAtiva?.tipo === 'operacoes' ? '5' : '2'}
                placeholder=${secaoCatalogoAtiva?.tipo === 'operacoes' ? 'O que é essa operação, para qual cliente, e como funciona no dia a dia — use este espaço como o formulário completo da operação.' : ''}
                value=${formItem.descricao}
                onInput=${(event) => setFormItem({ ...formItem, descricao: event.target.value })}
              ></textarea>
            </label>
            <label>
              <span>Tags</span>
              <input
                class="form-control"
                placeholder="Separadas por vírgula"
                value=${formItem.tags}
                onInput=${(event) => setFormItem({ ...formItem, tags: event.target.value })}
              />
            </label>
            <label>
              <span>Aplicável a</span>
              <select
                class="form-select"
                value=${formItem.aplicavel}
                onChange=${(event) => setFormItem({ ...formItem, aplicavel: event.target.value })}
              >
                <option value="todos">Todos os fluxos</option>
                <option value="fluxos_especificos">Fluxos específicos</option>
                <option value="somente_rh">Somente RH</option>
              </select>
            </label>
            <label class="is-wide">
              <span>Permissões relacionadas</span>
              <input
                class="form-control"
                placeholder="Ex.: configuracoes.editar, lgpd.configurar"
                value=${formItem.permissoes}
                onInput=${(event) => setFormItem({ ...formItem, permissoes: event.target.value })}
              />
            </label>
            <label class="settings-toggle-line">
              <input
                type="checkbox"
                checked=${formItem.ativo}
                onChange=${(event) => setFormItem({ ...formItem, ativo: event.target.checked })}
              />
              <span>Item ativo nos fluxos operacionais</span>
            </label>
            <//>
            ${secaoCatalogoAtiva?.tipo === 'etapas'
      ? html`
                  <label>
                    <span>Duração (minutos)</span>
                    <input
                      type="number"
                      min="0"
                      class="form-control"
                      placeholder="Ex.: 30"
                      value=${formItem.duracaoMinutos}
                      onInput=${(event) => setFormItem({ ...formItem, duracaoMinutos: event.target.value })}
                    />
                  </label>
                  <label>
                    <span>Tolerância extra (minutos)</span>
                    <input
                      type="number"
                      min="0"
                      class="form-control"
                      placeholder="Ex.: 5"
                      value=${formItem.toleranciaMinutos}
                      onInput=${(event) => setFormItem({ ...formItem, toleranciaMinutos: event.target.value })}
                    />
                  </label>
                `
      : null}
            ${secaoCatalogoAtiva?.tipo === 'motivos_eliminacao'
      ? html`
                  <label class="is-wide">
                    <span>Sub-causas deste motivo</span>
                    <input
                      class="form-control"
                      placeholder="Separadas por vírgula. Ex.: Não atendeu ligação, Cancelou por WhatsApp, Não justificou"
                      value=${formItem.subCausas}
                      onInput=${(event) => setFormItem({ ...formItem, subCausas: event.target.value })}
                    />
                    <small class="text-muted">Aparecem como detalhamento opcional ao eliminar um candidato com este motivo.</small>
                  </label>
                `
      : null}
            ${secaoCatalogoAtiva?.tipo === 'operacoes'
      ? html`
                  <details class="settings-form-section settings-form-accordion">
                  <summary class="settings-form-section-title">Cliente e escopo</summary>
                  <label>
                    <span>Cliente</span>
                    <input
                      class="form-control"
                      placeholder="Nome do cliente atendido por esta operação"
                      value=${formItem.cliente}
                      onInput=${(event) => setFormItem({ ...formItem, cliente: event.target.value })}
                    />
                  </label>
                  <label>
                    <span>Modalidade</span>
                    <select
                      class="form-select"
                      value=${formItem.modalidadeOperacao}
                      onChange=${(event) => setFormItem({ ...formItem, modalidadeOperacao: event.target.value })}
                    >
                      <option value="">Não informado</option>
                      <option value="presencial">Presencial</option>
                      <option value="hibrido">Híbrido</option>
                      <option value="remoto">Remoto</option>
                    </select>
                  </label>
                  <label>
                    <span>Previsão de colaboradores</span>
                    <input
                      type="number"
                      min="0"
                      class="form-control"
                      value=${formItem.headcountPrevisto}
                      onInput=${(event) => setFormItem({ ...formItem, headcountPrevisto: event.target.value })}
                    />
                  </label>
                  <label>
                    <span>SLA de atendimento</span>
                    <input
                      class="form-control"
                      placeholder="Ex.: 90% das chamadas em até 20s"
                      value=${formItem.slaAtendimento}
                      onInput=${(event) => setFormItem({ ...formItem, slaAtendimento: event.target.value })}
                    />
                  </label>
                  <label class="is-wide">
                    <span>Programas e softwares utilizados</span>
                    <input
                      class="form-control"
                      placeholder="Separados por vírgula. Ex.: Excel, CRM Interno, Discador"
                      value=${formItem.softwaresUtilizados}
                      onInput=${(event) => setFormItem({ ...formItem, softwaresUtilizados: event.target.value })}
                    />
                  </label>
                  <label>
                    <span>Finalidade da operação</span>
                    <select
                      class="form-select"
                      value=${formItem.finalidadeOperacao}
                      onChange=${(event) => setFormItem({ ...formItem, finalidadeOperacao: event.target.value })}
                    >
                      <option value="">Selecione</option>
                      ${FINALIDADES_OPERACAO.map((item) => html`<option key=${item} value=${item}>${item}</option>`)}
                    </select>
                  </label>
                  <label>
                    <span>Segmento de mercado</span>
                    <select
                      class="form-select"
                      value=${formItem.segmentoMercado}
                      onChange=${(event) => setFormItem({ ...formItem, segmentoMercado: event.target.value, areaSegmento: '' })}
                    >
                      <option value="">Selecione</option>
                      ${SEGMENTOS_MERCADO.map((item) => html`<option key=${item} value=${item}>${item}</option>`)}
                    </select>
                  </label>
                  <label>
                    <span>Área específica do segmento</span>
                    ${normalizarLista(AREAS_POR_SEGMENTO[formItem.segmentoMercado]).length
          ? html`
                          <select
                            class="form-select"
                            value=${formItem.areaSegmento}
                            onChange=${(event) => setFormItem({ ...formItem, areaSegmento: event.target.value })}
                          >
                            <option value="">Selecione</option>
                            ${AREAS_POR_SEGMENTO[formItem.segmentoMercado].map(
            (area) => html`<option key=${area} value=${area}>${area}</option>`,
          )}
                          </select>
                        `
          : html`
                          <input
                            class="form-control"
                            placeholder="Detalhe a área específica deste segmento"
                            disabled=${!formItem.segmentoMercado}
                            value=${formItem.areaSegmento}
                            onInput=${(event) => setFormItem({ ...formItem, areaSegmento: event.target.value })}
                          />
                        `}
                    <small class="text-muted">Usado para personalizar automaticamente provas e a análise de currículo desta operação.</small>
                  </label>
                  </details>

                  <details class="settings-form-section settings-form-accordion">
                  <summary class="settings-form-section-title">Sistemas e acesso</summary>
                  <div class="is-wide">
                    <div class="d-flex align-items-center justify-content-between mb-2">
                      <span>Sistemas e portais de acesso necessários</span>
                      <button type="button" class="btn btn-outline-secondary btn-sm" onClick=${adicionarSistemaAcesso}>
                        <${Icone} name="add" /> Adicionar sistema
                      </button>
                    </div>
                    
                    ${normalizarLista(formItem.sistemasAcesso).length
          ? normalizarLista(formItem.sistemasAcesso).map(
            (sistema, indice) => html`
                            <div key=${indice} class="row g-2 align-items-start mb-2">
                              <div class="col-md-5">
                                <input
                                  class="form-control"
                                  placeholder="Nome do sistema/portal"
                                  value=${sistema.nome}
                                  onInput=${(event) => atualizarSistemaAcesso(indice, 'nome', event.target.value)}
                                />
                              </div>
                              <div class="col-md-6">
                                <input
                                  class="form-control"
                                  placeholder="Observação (opcional)"
                                  value=${sistema.descricao}
                                  onInput=${(event) => atualizarSistemaAcesso(indice, 'descricao', event.target.value)}
                                />
                              </div>
                              <div class="col-md-1">
                                <button
                                  type="button"
                                  class="btn btn-outline-danger btn-sm"
                                  aria-label="Remover sistema"
                                  onClick=${() => removerSistemaAcesso(indice)}
                                >
                                  <${Icone} name="close" />
                                </button>
                              </div>
                            </div>
                          `,
          )
          : html`<p class="text-muted small mb-0">Nenhum sistema adicionado ainda.</p>`}
                  </div>
                  </details>

                  <details class="settings-form-section settings-form-accordion">
                  <summary class="settings-form-section-title">Localização e jornada</summary>
                  <label>
                    <span>Unidade</span>
                    <select
                      class="form-select"
                      value=${formItem.unidadeTipo}
                      onChange=${(event) => setFormItem({ ...formItem, unidadeTipo: event.target.value })}
                    >
                      <option value="">Selecione</option>
                      ${UNIDADE_TIPOS_OPERACAO.map((item) => html`<option key=${item.value} value=${item.value}>${item.label}</option>`)}
                    </select>
                  </label>
                  ${formItem.unidadeTipo === 'em_loco'
          ? html`
                        <p class="is-wide text-muted small mb-0">
                          Usa o endereço principal da empresa, cadastrado no topo desta tela (acesso restrito a quem edita Configurações).
                        </p>
                      `
          : null}
                  ${formItem.unidadeTipo === 'alocado_cliente'
          ? html`
                        <label class="is-wide">
                          <span>Endereço alocado ao cliente</span>
                          <input
                            class="form-control"
                            placeholder="Endereço completo do cliente"
                            value=${formItem.unidadeEnderecoCliente}
                            onInput=${(event) => setFormItem({ ...formItem, unidadeEnderecoCliente: event.target.value })}
                          />
                        </label>
                      `
          : null}
                  ${formItem.unidadeTipo === 'hibrido'
          ? html`
                        <div class="is-wide">
                          <div class="d-flex align-items-center justify-content-between mb-2">
                            <span>Endereços do modelo híbrido</span>
                            <button type="button" class="btn btn-outline-secondary btn-sm" onClick=${adicionarEnderecoHibrido}>
                              <${Icone} name="add" /> Adicionar endereço
                            </button>
                          </div>
                          ${normalizarLista(formItem.unidadeEnderecosHibrido).length
              ? normalizarLista(formItem.unidadeEnderecosHibrido).map(
                (endereco, indice) => html`
                                <div key=${indice} class="row g-2 align-items-start mb-2">
                                  <div class="col-md-11">
                                    <input
                                      class="form-control"
                                      placeholder="Endereço"
                                      value=${endereco}
                                      onInput=${(event) => atualizarEnderecoHibrido(indice, event.target.value)}
                                    />
                                  </div>
                                  <div class="col-md-1">
                                    <button type="button" class="btn btn-outline-danger btn-sm" aria-label="Remover endereço" onClick=${() => removerEnderecoHibrido(indice)}>
                                      <${Icone} name="close" />
                                    </button>
                                  </div>
                                </div>
                              `,
              )
              : html`<p class="text-muted small mb-0">Nenhum endereço adicionado ainda.</p>`}
                        </div>
                      `
          : null}
                  <div class="is-wide">
                    <span>Jornada de trabalho</span>
                    <p class="text-muted small mb-2">Pode marcar mais de uma — supervisores e outras funções costumam ter escalas diferentes da operação.</p>
                    <div class="d-flex flex-wrap gap-3">
                      ${JORNADAS_OPERACAO.map(
            (item) => html`
                            <label key=${item.value} class="settings-toggle-line" style=${{ minWidth: '0' }}>
                              <input
                                type="checkbox"
                                checked=${normalizarLista(formItem.jornadasTrabalho).includes(item.value)}
                                onChange=${() => alternarJornadaOperacao(item.value)}
                              />
                              <span>${item.label}</span>
                            </label>
                          `,
          )}
                    </div>
                  </div>
                  <label>
                    <span>Horário da escala (turno)</span>
                    <input
                      class="form-control"
                      placeholder="Ex.: Manhã, Tarde, Madrugada/Noite ou 14:00 às 20:20"
                      value=${formItem.turnoEscala}
                      onInput=${(event) => setFormItem({ ...formItem, turnoEscala: event.target.value })}
                    />
                  </label>
                  <label class="settings-toggle-line">
                    <input
                      type="checkbox"
                      checked=${formItem.necessitaDisponibilidade}
                      onChange=${(event) => setFormItem({ ...formItem, necessitaDisponibilidade: event.target.checked })}
                    />
                    <span>Necessita disponibilidade de horário</span>
                  </label>
                  </details>

                  <details class="settings-form-section settings-form-accordion">
                  <summary class="settings-form-section-title">Descrição detalhada</summary>
                  <label class="is-wide">
                    <span>Descrição do cliente</span>
                    <textarea
                      class="form-control"
                      rows="3"
                      value=${formItem.descricaoCliente}
                      onInput=${(event) => setFormItem({ ...formItem, descricaoCliente: event.target.value })}
                    ></textarea>
                  </label>
                  <label class="is-wide">
                    <span>Descrição das atividades</span>
                    <textarea
                      class="form-control"
                      rows="3"
                      placeholder="Como funciona a operação no dia a dia"
                      value=${formItem.descricaoAtividades}
                      onInput=${(event) => setFormItem({ ...formItem, descricaoAtividades: event.target.value })}
                    ></textarea>
                  </label>
                  </details>
                `
      : null}
            <label class="is-wide">
              <span>Justificativa</span>
              <input
                class="form-control"
                value=${formItem.justificativa}
                onInput=${(event) => setFormItem({ ...formItem, justificativa: event.target.value })}
              />
            </label>
            ${!['operacoes', 'etapas', 'motivos_eliminacao'].includes(secaoCatalogoAtiva?.tipo)
      ? html`
                  <details class="settings-json-details is-wide">
                    <summary>Payload JSON avançado</summary>
                    <textarea
                      class="form-control font-monospace"
                      rows="5"
                      value=${formItem.payloadJson}
                      onInput=${(event) => setFormItem({ ...formItem, payloadJson: event.target.value })}
                    ></textarea>
                  </details>
                `
      : null}
            ${erro ? html`<div class="alert alert-danger c24-feedback is-wide mb-0" role="alert">${erro}</div>` : null}
            ${feedback ? html`<div class="alert alert-success c24-feedback is-wide mb-0" role="status">${feedback}</div>` : null}
            <footer class="settings-form-footer is-wide">
              <button type="submit" class="btn btn-primary" disabled=${salvando || !secaoCatalogoAtiva || !(controlador.possuiPermissao('configuracoes.editar') || (secaoCatalogoAtiva?.tipo === 'operacoes' && controlador.possuiPermissao('operacoes.editar')))}>
                <${Icone} name="check" /> ${salvando ? 'Salvando...' : 'Salvar'}
              </button>
              <button type="button" class="btn btn-outline-secondary" onClick=${() => { setFormItem(FORM_ITEM_INICIAL); setErro(''); setFeedback(''); }}>
                Limpar
              </button>
            </footer>
          </form>
          `}
        </section>

        <section class="c24-card settings-catalog-list-card">
          <header class="c24-card-header">
            <div>
              <span class="c24-eyebrow">${secaoCatalogoAtiva?.label || 'Regras'}</span>
              <h3>Itens cadastrados</h3>
              <p>Desative itens usados nos fluxos; não remova fisicamente.</p>
            </div>
            <div class="settings-card-actions">
              <button type="button" class="btn btn-primary btn-sm" onClick=${() => setFormItem(FORM_ITEM_INICIAL)}>
                <${Icone} name="add" />
              </button>
            </div>
          </header>

          <div class="c24-filter-bar settings-catalog-filter">
            <${FilterField} label="Buscar" icon="search">
              <input
                class="form-control"
                value=${filtrosCatalogo.busca}
                placeholder="Nome, chave ou categoria"
                onInput=${(event) => setFiltrosCatalogo({ ...filtrosCatalogo, busca: event.target.value })}
              />
            </${FilterField}>
            <${FilterField} label="Status">
              <select
                class="form-select"
                value=${filtrosCatalogo.status}
                onChange=${(event) => setFiltrosCatalogo({ ...filtrosCatalogo, status: event.target.value })}
              >
                ${STATUS_ITEM.map(
      (item) => html`<option key=${item.value} value=${item.value}>${item.label}</option>`,
    )}
              </select>
            </${FilterField}>
          </div>

          ${itensCatalogoFiltrados.length
      ? html`
                      <div class="settings-catalog-items">
                        ${itensCatalogoFiltrados.map(
            (item) => html`
                            <article class=${`settings-catalog-item ${String(item.id_item) === String(formItem.id_item) ? 'is-active' : ''}`.trim()} key=${item.id_item}>
                              <button type="button" class="settings-catalog-item-main" onClick=${() => editarItem(item)}>
                                <span
                                  class="settings-catalog-icon"
                                  style=${secaoCatalogoAtiva?.tipo === 'operacoes' && item.payload?.cor_tag
                ? { color: item.payload.cor_tag, borderColor: item.payload.cor_tag }
                : {}}
                                ><${Icone} name=${CATALOGO_ICONS[secaoCatalogoAtiva?.tipo] || 'settings'} /></span>
                                <span>
                                  <strong>${item.nome || '-'}</strong>
                                  <small>${item.descricao || item.categoria || item.chave || 'Sem descrição'}</small>
                                </span>
                              </button>
                              <div class="settings-catalog-item-actions">
                                <${Badge} label=${item.ativo ? 'Ativo' : 'Inativo'} tone=${item.ativo ? 'success' : 'muted'} />
                                <${MenuAcoesProcesso}
                                  ariaLabel="Ações do item"
                                  acoes=${[
                { key: 'editar', label: 'Editar', icon: 'edit', onClick: () => editarItem(item) },
                { key: 'duplicar', label: 'Duplicar', icon: 'content_copy', onClick: () => duplicarItem(item) },
                {
                  key: 'arquivar',
                  label: 'Arquivar',
                  icon: 'archive',
                  danger: true,
                  disabled: !item.ativo,
                  onClick: () => desativarItem(item),
                },
              ]}
                                />
                              </div>
                            </article>
                          `,
          )}
                      </div>
                      <div class="settings-list-footer">
                        <span>${itensCatalogoFiltrados.length} exibidos de ${itensCatalogo.length}</span>
                        <button type="button" class="c24-link-btn" onClick=${() => setFiltrosCatalogo({ busca: '', status: 'todos' })}>
                          Ver todos
                        </button>
                      </div>
                    `
          : html`
                      <${EmptyPanel}
                        icon="inventory_2"
                        title="Sem itens"
                        text="Cadastre o primeiro item reutilizável deste catálogo."
                        action=${html`<button type="button" class="btn btn-primary btn-sm" onClick=${() => setFormItem(FORM_ITEM_INICIAL)}>Novo item</button>`}
                      />
                    `}
        </section>
      </div>
    </div>
  `;


  const SECOES_OPERACAO = [
    { id: 'identificacao', rotulo: 'Identificação' },
    { id: 'cliente', rotulo: 'Cliente e escopo' },
    { id: 'sistemas', rotulo: 'Sistemas e acesso' },
    { id: 'localizacao', rotulo: 'Localização e jornada' },
    { id: 'descricao', rotulo: 'Descrição detalhada' },
  ];

  const textoEnderecoPrincipal = enderecoPrincipalItem
    ? `${formEndereco.rua}${formEndereco.numero ? `, ${formEndereco.numero}` : ''} — ${formEndereco.bairro || ''} ${formEndereco.cidade || ''}${formEndereco.uf ? `/${formEndereco.uf}` : ''}${formEndereco.cep ? ` — CEP ${formEndereco.cep}` : ''}`
    : 'Nenhum endereço cadastrado ainda.';

  const salvarOperacaoNova = (event) => {
    // Erro de validação leva para a primeira aba com problema e marca essa aba com um ponto vermelho.
    if (!String(formItem.nome || '').trim()) {
      event.preventDefault();
      setAbaOperacao('cadastro');
      setSecaoOperacao('identificacao');
      setSecoesComErro(['identificacao']);
      setFeedback('');
      setErro('Informe o nome da operação antes de salvar.');
      return;
    }
    setSecoesComErro([]);
    salvarItem(event);
  };

  const renderOperacoes = () => {
    const podeEditarOperacao = controlador.possuiPermissao('configuracoes.editar') || controlador.possuiPermissao('operacoes.editar');
    const mensagem = erro || feedback;
    const ativos = itensCatalogo.filter((item) => item.ativo).length;
    const ultima = metricasOperacoes[2]?.value || '—';
    const campo = (rotulo, colunas, controle, extra = {}) => html`<${CampoConsole} rotulo=${rotulo} colunas=${colunas} ...${extra}>${controle}</${CampoConsole}>`;
    const painelSecao = () => {
      if (secaoOperacao === 'identificacao') {
        return html`
          ${campo('Nome', 3, (p) => html`<input ...${p} value=${formItem.nome} placeholder="Nome da operação" required onInput=${(e) => { setFormItem({ ...formItem, nome: e.target.value }); setSecoesComErro([]); }} />`, { erro: secoesComErro.includes('identificacao') && !String(formItem.nome || '').trim() ? 'Informe o nome.' : undefined })}
          ${campo('Chave/Tag (automática)', 3, (p) => html`<input ...${p} readOnly value=${String(formItem.nome || '').toUpperCase() || '—'} />`)}
          ${campo('Tipo', 3, (p) => html`<select ...${p} value=${formItem.tipoUnidade || 'operacao'} onChange=${(e) => setFormItem({ ...formItem, tipoUnidade: e.target.value })}>
            ${TIPOS_UNIDADE.map((t) => html`<option key=${t.value} value=${t.value}>${t.label}</option>`)}</select>`)}
          ${campo('Módulo', 3, (p) => html`<select ...${p} value=${formItem.modulo || 'operacao'} onChange=${(e) => setFormItem({ ...formItem, modulo: e.target.value })}>
            ${modulosDaUnidade().map((m) => html`<option key=${m.chave} value=${m.chave}>${m.nome}</option>`)}</select>`,
    { dica: 'Obrigatório. A unidade só aparece no “Vale para” da Central de Acessos deste módulo.' })}
          ${itemEmEdicao && (itemEmEdicao.modulo || 'operacao') !== (formItem.modulo || 'operacao') ? html`<p class="cx-legenda cx-op-total" role="status">Ao mudar de ${nomeModuloUnidade(itemEmEdicao.modulo || 'operacao')} para ${nomeModuloUnidade(formItem.modulo)}, a unidade sai do “Vale para” de ${nomeModuloUnidade(itemEmEdicao.modulo || 'operacao')} e as exceções de acesso dela lá deixam de valer. As pessoas continuam ligadas à unidade.</p>` : null}
          ${campo('Tipo de operação', 2, (p) => html`<select ...${p} value=${formItem.categoria} onChange=${(e) => setFormItem({ ...formItem, categoria: e.target.value })}>
            <option value="">Selecione</option>
            ${TIPOS_OPERACAO.map((tipo) => html`<option key=${tipo} value=${tipo}>${tipo}</option>`)}
            ${formItem.categoria && !TIPOS_OPERACAO.includes(formItem.categoria) ? html`<option value=${formItem.categoria}>${formItem.categoria} (legado)</option>` : null}
          </select>`)}
          ${campo('Criticidade', 2, (p) => html`<select ...${p} value=${formItem.criticidade} onChange=${(e) => setFormItem({ ...formItem, criticidade: e.target.value })}>
            <option value="operacional">Operacional</option><option value="atencao">Atenção</option><option value="critica">Crítica</option></select>`)}
          ${campo('Cor da tag', 2, (p) => html`<input ...${p} type="color" class="cx-cor" value=${formItem.corTag || '#2563eb'} onInput=${(e) => setFormItem({ ...formItem, corTag: e.target.value })} />`)}
          ${campo('Visão geral e como funciona', 6, (p) => html`<textarea ...${p} rows="3" placeholder="O que é essa operação, para qual cliente, e como funciona no dia a dia — use este espaço como o formulário completo da operação." value=${formItem.descricao} onInput=${(e) => setFormItem({ ...formItem, descricao: e.target.value })}></textarea>`)}
          ${campo('Tags', 2, (p) => html`<input ...${p} placeholder="Separadas por vírgula" value=${formItem.tags} onInput=${(e) => setFormItem({ ...formItem, tags: e.target.value })} />`)}
          ${campo('Aplicável a', 2, (p) => html`<select ...${p} value=${formItem.aplicavel} onChange=${(e) => setFormItem({ ...formItem, aplicavel: e.target.value })}>
            <option value="todos">Todos os fluxos</option><option value="fluxos_especificos">Fluxos específicos</option><option value="somente_rh">Somente RH</option></select>`)}
          ${campo('Permissões relacionadas', 2, (p) => html`<input ...${p} placeholder="Ex.: configuracoes.editar, lgpd.configurar" value=${formItem.permissoes} onInput=${(e) => setFormItem({ ...formItem, permissoes: e.target.value })} />`)}
          <div class="cx-campo cx-campo--caixa"><label class="cx-caixa"><input type="checkbox" checked=${formItem.ativo} onChange=${(e) => setFormItem({ ...formItem, ativo: e.target.checked })} /><span>Item ativo nos fluxos operacionais</span></label></div>`;
      }
      if (secaoOperacao === 'cliente') {
        const areas = normalizarLista(AREAS_POR_SEGMENTO[formItem.segmentoMercado]);
        return html`
          ${campo('Cliente', 3, (p) => html`<input ...${p} placeholder="Nome do cliente atendido por esta operação" value=${formItem.cliente} onInput=${(e) => setFormItem({ ...formItem, cliente: e.target.value })} />`)}
          ${campo('Modalidade', 3, (p) => html`<select ...${p} value=${formItem.modalidadeOperacao} onChange=${(e) => setFormItem({ ...formItem, modalidadeOperacao: e.target.value })}>
            <option value="">Não informado</option><option value="presencial">Presencial</option><option value="hibrido">Híbrido</option><option value="remoto">Remoto</option></select>`)}
          ${campo('Previsão de colaboradores', 2, (p) => html`<input ...${p} type="number" min="0" value=${formItem.headcountPrevisto} onInput=${(e) => setFormItem({ ...formItem, headcountPrevisto: e.target.value })} />`)}
          ${campo('SLA de atendimento', 4, (p) => html`<input ...${p} placeholder="Ex.: 90% das chamadas em até 20s" value=${formItem.slaAtendimento} onInput=${(e) => setFormItem({ ...formItem, slaAtendimento: e.target.value })} />`)}
          ${campo('Programas e softwares utilizados', 6, (p) => html`<input ...${p} placeholder="Separados por vírgula. Ex.: Excel, CRM Interno, Discador" value=${formItem.softwaresUtilizados} onInput=${(e) => setFormItem({ ...formItem, softwaresUtilizados: e.target.value })} />`)}
          ${campo('Finalidade da operação', 2, (p) => html`<select ...${p} value=${formItem.finalidadeOperacao} onChange=${(e) => setFormItem({ ...formItem, finalidadeOperacao: e.target.value })}>
            <option value="">Selecione</option>${FINALIDADES_OPERACAO.map((item) => html`<option key=${item} value=${item}>${item}</option>`)}</select>`)}
          ${campo('Segmento de mercado', 2, (p) => html`<select ...${p} value=${formItem.segmentoMercado} onChange=${(e) => setFormItem({ ...formItem, segmentoMercado: e.target.value, areaSegmento: '' })}>
            <option value="">Selecione</option>${SEGMENTOS_MERCADO.map((item) => html`<option key=${item} value=${item}>${item}</option>`)}</select>`)}
          ${campo('Área específica do segmento', 2, (p) => (areas.length
      ? html`<select ...${p} value=${formItem.areaSegmento} onChange=${(e) => setFormItem({ ...formItem, areaSegmento: e.target.value })}>
              <option value="">Selecione</option>${AREAS_POR_SEGMENTO[formItem.segmentoMercado].map((area) => html`<option key=${area} value=${area}>${area}</option>`)}</select>`
      : html`<input ...${p} placeholder="Detalhe a área específica" disabled=${!formItem.segmentoMercado} value=${formItem.areaSegmento} onInput=${(e) => setFormItem({ ...formItem, areaSegmento: e.target.value })} />`),
    { dica: 'Usado para personalizar automaticamente provas e a análise de currículo desta operação.' })}`;
      }
      if (secaoOperacao === 'sistemas') {
        const sistemas = normalizarLista(formItem.sistemasAcesso);
        return html`<div class="cx-op-lista">
          <div class="cx-op-lista-cab"><span class="cx-campo-rotulo">Sistemas e portais de acesso necessários</span>
            <button type="button" class="cx-btn cx-btn--sm" onClick=${adicionarSistemaAcesso}><${IconeCx} nome="add" />Adicionar sistema</button></div>
          ${sistemas.length ? sistemas.map((sistema, indice) => html`<div key=${indice} class="cx-op-linha">
            <input aria-label="Nome do sistema/portal" placeholder="Nome do sistema/portal" value=${sistema.nome} onInput=${(e) => atualizarSistemaAcesso(indice, 'nome', e.target.value)} />
            <input aria-label="Observação" placeholder="Observação (opcional)" value=${sistema.descricao} onInput=${(e) => atualizarSistemaAcesso(indice, 'descricao', e.target.value)} />
            <button type="button" class="cx-icone-btn cx-icone-btn--borda" aria-label="Remover sistema" onClick=${() => removerSistemaAcesso(indice)}><${IconeCx} nome="close" /></button>
          </div>`) : html`<p class="cx-legenda">Nenhum sistema adicionado ainda.</p>`}
        </div>`;
      }
      if (secaoOperacao === 'localizacao') {
        const hibridos = normalizarLista(formItem.unidadeEnderecosHibrido);
        return html`
          ${campo('Unidade', 3, (p) => html`<select ...${p} value=${formItem.unidadeTipo} onChange=${(e) => setFormItem({ ...formItem, unidadeTipo: e.target.value })}>
            <option value="">Selecione</option>${UNIDADE_TIPOS_OPERACAO.map((item) => html`<option key=${item.value} value=${item.value}>${item.label}</option>`)}</select>`)}
          ${campo('Horário da escala (turno)', 3, (p) => html`<input ...${p} placeholder="Ex.: Manhã, Tarde, Madrugada/Noite ou 14:00 às 20:20" value=${formItem.turnoEscala} onInput=${(e) => setFormItem({ ...formItem, turnoEscala: e.target.value })} />`)}
          ${formItem.unidadeTipo === 'em_loco' ? html`<p class="cx-legenda cx-op-total">Usa o endereço principal da empresa, cadastrado no topo desta tela (acesso restrito a quem edita Configurações).</p>` : null}
          ${formItem.unidadeTipo === 'alocado_cliente' ? campo('Endereço alocado ao cliente', 6, (p) => html`<input ...${p} placeholder="Endereço completo do cliente" value=${formItem.unidadeEnderecoCliente} onInput=${(e) => setFormItem({ ...formItem, unidadeEnderecoCliente: e.target.value })} />`) : null}
          ${formItem.unidadeTipo === 'hibrido' ? html`<div class="cx-op-lista cx-op-total">
            <div class="cx-op-lista-cab"><span class="cx-campo-rotulo">Endereços do modelo híbrido</span>
              <button type="button" class="cx-btn cx-btn--sm" onClick=${adicionarEnderecoHibrido}><${IconeCx} nome="add" />Adicionar endereço</button></div>
            ${hibridos.length ? hibridos.map((endereco, indice) => html`<div key=${indice} class="cx-op-linha cx-op-linha--uma">
              <input aria-label="Endereço" placeholder="Endereço" value=${endereco} onInput=${(e) => atualizarEnderecoHibrido(indice, e.target.value)} />
              <button type="button" class="cx-icone-btn cx-icone-btn--borda" aria-label="Remover endereço" onClick=${() => removerEnderecoHibrido(indice)}><${IconeCx} nome="close" /></button>
            </div>`) : html`<p class="cx-legenda">Nenhum endereço adicionado ainda.</p>`}</div>` : null}
          <div class="cx-campo" style=${{ '--cx-cols': 6 }}>
            <span class="cx-campo-rotulo" id="cx-jornada-rotulo">Jornada de trabalho</span>
            <span class="cx-campo-dica">Pode marcar mais de uma — supervisores e outras funções costumam ter escalas diferentes da operação.</span>
            <div class="cx-op-caixas" role="group" aria-labelledby="cx-jornada-rotulo">${JORNADAS_OPERACAO.map((item) => html`<label key=${item.value} class="cx-caixa"><input type="checkbox" checked=${normalizarLista(formItem.jornadasTrabalho).includes(item.value)} onChange=${() => alternarJornadaOperacao(item.value)} /><span>${item.label}</span></label>`)}</div>
          </div>
          <div class="cx-campo cx-campo--caixa"><label class="cx-caixa"><input type="checkbox" checked=${formItem.necessitaDisponibilidade} onChange=${(e) => setFormItem({ ...formItem, necessitaDisponibilidade: e.target.checked })} /><span>Necessita disponibilidade de horário</span></label></div>`;
      }
      return html`
        ${campo('Descrição do cliente', 6, (p) => html`<textarea ...${p} rows="4" value=${formItem.descricaoCliente} onInput=${(e) => setFormItem({ ...formItem, descricaoCliente: e.target.value })}></textarea>`)}
        ${campo('Descrição das atividades', 6, (p) => html`<textarea ...${p} rows="4" placeholder="Como funciona a operação no dia a dia" value=${formItem.descricaoAtividades} onInput=${(e) => setFormItem({ ...formItem, descricaoAtividades: e.target.value })}></textarea>`)}`;
    };

    return html`
    <${PaginaConsole}>
      <${CabecalhoConsole}
        sobretitulo="Console - Administração"
        titulo="Unidades"
      />
      <div class="cx-resumos">
        <${CardResumo} icone="check_circle" tom="sucesso" rotulo="Itens ativos" valor=${`${ativos}`} complemento=${ativos === 1 ? 'unidade' : 'unidades'} />
        <${CardResumo} icone="archive" rotulo="Itens arquivados" valor=${`${itensCatalogo.length - ativos}`} complemento=${`· ${itensCatalogo.length} no total`} />
        <${CardResumo} icone="history" rotulo="Última atualização" valor=${String(ultima)} texto=${true} />
        <${CardResumo} icone="apartment" rotulo="Endereço principal" valor=${textoEnderecoPrincipal} texto=${true}
          acao=${podeEditarOperacao ? html`<button type="button" class="cx-btn cx-btn--sm" onClick=${() => setEditandoEndereco(true)}>${enderecoPrincipalItem ? 'Editar' : 'Cadastrar'}</button>` : null} />
      </div>

      <div class="cx-op-corpo cx-cresce">
        <${CardDados}
          sobretitulo="Unidades"
          titulo="Operações e setores"
          legenda="Desative itens usados nos fluxos; não remova fisicamente."
          acoes=${html`<button type="button" class="cx-icone-btn cx-icone-btn--quadrado" aria-label="Nova unidade" title="Nova unidade" onClick=${() => { setFormItem({ ...FORM_ITEM_INICIAL, modulo: filtrosCatalogo.modulo || 'operacao', tipoUnidade: filtrosCatalogo.tipo || 'operacao' }); setErro(''); setFeedback(''); setSecoesComErro([]); }}><${IconeCx} nome="add" /></button>`}
          rodape=${html`<span>${itensCatalogoFiltrados.length} exibidos de ${itensCatalogo.length}</span><span class="cx-rodape-espaco"></span>
            <button type="button" class="cx-btn cx-btn--texto cx-btn--sm" onClick=${() => setFiltrosCatalogo({ busca: '', status: 'todos', tipo: '', modulo: '' })}>Ver todos</button>`}
        >
          <div class="cx-op-filtros">
            <label class="cx-busca"><${IconeCx} nome="search" /><input type="search" value=${filtrosCatalogo.busca} placeholder="Nome, chave ou categoria" aria-label="Buscar por nome, chave ou categoria" onInput=${(e) => setFiltrosCatalogo({ ...filtrosCatalogo, busca: e.target.value })} /></label>
            <select class="cx-select" aria-label="Status" value=${filtrosCatalogo.status} onChange=${(e) => setFiltrosCatalogo({ ...filtrosCatalogo, status: e.target.value })}>
              ${STATUS_ITEM.map((item) => html`<option key=${item.value} value=${item.value}>${item.label}</option>`)}
            </select>
            <select class="cx-select" aria-label="Tipo" value=${filtrosCatalogo.tipo} onChange=${(e) => setFiltrosCatalogo({ ...filtrosCatalogo, tipo: e.target.value })}>
              <option value="">Tipos</option>${TIPOS_UNIDADE.map((t) => html`<option key=${t.value} value=${t.value}>${t.value === 'setor' ? 'Setores' : 'Operações'}</option>`)}
            </select>
            <select class="cx-select" aria-label="Módulo" value=${filtrosCatalogo.modulo} onChange=${(e) => setFiltrosCatalogo({ ...filtrosCatalogo, modulo: e.target.value })}>
              <option value="">Módulos</option>${modulosDaUnidade().map((m) => html`<option key=${m.chave} value=${m.chave}>${m.nome}</option>`)}
            </select>
          </div>
          ${itensCatalogoFiltrados.length ? html`<ul class="cx-op-itens">
            ${itensCatalogoFiltrados.map((item) => html`<li key=${item.id_item} class=${`cx-op-item ${String(item.id_item) === String(formItem.id_item) ? 'is-ativo' : ''}`.trim()}>
              <button type="button" class="cx-op-item-main" onClick=${() => { editarItem(item); setSecoesComErro([]); }}>
                <span class=${`cx-op-icone ${item.ativo ? '' : 'is-inativo'}`.trim()} style=${item.ativo && item.payload?.cor_tag ? { color: item.payload.cor_tag } : undefined}><${IconeCx} nome="apartment" /></span>
                <span class="cx-op-item-texto"><strong class="cx-trunca" title=${item.nome || '-'}>${item.nome || '-'}</strong><small class="cx-trunca" title=${item.categoria || item.descricao || ''}>${(item.tipo_unidade === 'setor' ? 'Setor' : 'Operação')} · ${nomeModuloUnidade(item.modulo || 'operacao')}</small></span>
              </button>
              <${PilulaStatus} variante=${item.ativo ? 'ativo' : 'inativo'} />
              <${MenuAcoesProcesso} ariaLabel=${`Ações de ${item.nome || 'item'}`} icon="more_horiz" triggerClassName="cx-icone-btn cx-icone-btn--borda"
                acoes=${[
        { key: 'editar', label: 'Editar', icon: 'edit', onClick: () => editarItem(item) },
        { key: 'duplicar', label: 'Duplicar', icon: 'content_copy', onClick: () => duplicarItem(item) },
        { key: 'arquivar', label: 'Arquivar', icon: 'archive', danger: true, disabled: !item.ativo, onClick: () => desativarItem(item) },
        { key: 'excluir', label: 'Excluir', icon: 'delete', danger: true, disabled: item.ativo || !podeEditarOperacao, title: item.ativo ? 'Arquive a operação antes de excluir' : 'Excluir definitivamente', onClick: () => setOperacaoExcluir(item) },
      ]} />
            </li>`)}
          </ul>` : html`<${EstadoConsole} mensagem=${itensCatalogo.length ? 'Nenhum item para este filtro.' : 'Cadastre o primeiro item reutilizável deste catálogo.'} rotuloAcao=${itensCatalogo.length ? 'Limpar filtros' : 'Novo item'} aoAcao=${() => (itensCatalogo.length ? setFiltrosCatalogo({ busca: '', status: 'todos' }) : setFormItem(FORM_ITEM_INICIAL))} />`}
        </${CardDados}>

        <form class="cx-op-form-wrap" noValidate onSubmit=${salvarOperacaoNova}>
        <${CardDados}
          formulario=${true}
          sobretitulo="Unidades"
          titulo=${formItem.id_item ? 'Editar unidade' : 'Nova unidade'}
          legenda="Preencha os dados desta operação — eles passam a valer em Processos, Provas e Treinamentos."
          acoes=${itemEmEdicao ? html`<div class="cx-cab-acoes">
            <span class="cx-op-ativo"><span aria-hidden="true">${itemEmEdicao.ativo ? 'Ativa' : 'Inativa'}</span>
              <${InterruptorCx} ativo=${Boolean(itemEmEdicao.ativo)} desabilitado=${!podeEditarOperacao} rotulo=${itemEmEdicao.ativo ? 'Desativar operação' : 'Ativar operação'} aoMudar=${(ligar) => alternarAtivoOperacao(itemEmEdicao, ligar)} /></span>
            <button type="button" class="cx-btn cx-btn--sm" onClick=${() => duplicarItem(itemEmEdicao)}><${IconeCx} nome="content_copy" />Duplicar</button></div>` : null}
          rodape=${abaOperacao === 'cadastro' ? html`
            <label class="cx-op-just"><span class="cx-campo-rotulo">Justificativa</span>
              <input aria-label="Justificativa" value=${formItem.justificativa} onInput=${(e) => setFormItem({ ...formItem, justificativa: e.target.value })} /></label>
            <button type="button" class="cx-btn" onClick=${() => { setFormItem(FORM_ITEM_INICIAL); setErro(''); setFeedback(''); setSecoesComErro([]); }}>Limpar</button>
            <button type="submit" class="cx-btn cx-btn--primario" disabled=${salvando || !secaoCatalogoAtiva || !podeEditarOperacao}>
              ${salvando ? html`<span class="cx-spinner" aria-hidden="true"></span>` : html`<${IconeCx} nome="check" />`}${salvando ? 'Salvando...' : 'Salvar'}</button>` : null}
        >
          <div class="cx-op-abas">
            <${AbasConsole} prefixo="op-modo" rotulo="Seções da operação" itens=${[{ id: 'cadastro', rotulo: 'Cadastro' }, ...(controlador.possuiPermissao('configuracoes.editar') ? [{ id: 'ambiente', rotulo: 'Configurar ambiente' }] : [])]} ativa=${abaOperacao} aoMudar=${setAbaOperacao} />
            ${abaOperacao === 'cadastro' ? html`<${AbasConsole} variante="sublinhada" prefixo="op-secao" rotulo="Dados da operação"
              itens=${SECOES_OPERACAO.map((s, i) => ({ id: s.id, rotulo: s.rotulo, numero: String(i + 1), erro: secoesComErro.includes(s.id) }))} ativa=${secaoOperacao} aoMudar=${setSecaoOperacao} />` : null}
          </div>
          ${mensagem ? html`<div class=${`alert ${erro ? 'alert-danger' : 'alert-success'} c24-feedback cx-op-msg`} role=${erro ? 'alert' : 'status'}>${mensagem}</div>` : null}
          ${abaOperacao === 'ambiente' && controlador.possuiPermissao('configuracoes.editar')
      ? html`<div class="cx-op-painel" role="tabpanel"><${AbaAmbienteOperacao}
              chave=${formItem.id_item ? (formItem.chave || String(formItem.nome || '').toUpperCase()) : ''}
              nome=${formItem.nome}
              podeEditar=${controlador.possuiPermissao('configuracoes.editar')}
              podeEditarOrganizacao=${controlador.possuiPermissao('monitoria.equipes')}
              podeIdentidade=${ehAdministrador && controlador.possuiPermissao('monitoria.configurar')}
              onFeedback=${(m) => { setErro(''); setFeedback(m); }}
              onErro=${(m) => { setFeedback(''); setErro(m); }} /></div>`
      : html`<div class="cx-op-painel" role="tabpanel" id=${idPainel('op-secao', secaoOperacao)} aria-labelledby=${idAba('op-secao', secaoOperacao)}><div class="cx-form-grade">${painelSecao()}</div></div>`}
        </${CardDados}>
        </form>
      </div>
    </${PaginaConsole}>
    <${ModalConfirmacaoAcao}
      aberto=${Boolean(operacaoExcluir)}
      titulo="Excluir operação"
      descricao=${`Deseja excluir "${operacaoExcluir?.nome || ''}" definitivamente?`}
      consequencia="A operação é removida do catálogo e deixa de existir como opção em Processos, Provas e Treinamentos. Operações com monitorias não podem ser excluídas."
      reversibilidade="Esta ação não pode ser desfeita."
      textoConfirmar="Excluir"
      tipo="destrutivo"
      carregando=${excluindoOperacao}
      onClose=${() => setOperacaoExcluir(null)}
      onConfirm=${confirmarExclusaoOperacao}
    />
    <${ModalPadrao} aberto=${editandoEndereco} titulo="Endereço principal da empresa" onClose=${() => setEditandoEndereco(false)}>
      <form class="settings-endereco-form" onSubmit=${salvarEnderecoPrincipal}>
        ${[['rua', 'Rua/Avenida', 'is-wide'], ['numero', 'Número', 'endereco-numero'], ['complemento', 'Complemento', ''], ['bairro', 'Bairro', ''], ['cidade', 'Cidade', ''], ['uf', 'UF', 'endereco-uf'], ['cep', 'CEP', 'endereco-cep']].map(([chave, rotulo, classe]) => html`
          <label key=${chave} class=${classe}><span>${rotulo}</span>
            <input class="form-control" maxlength=${chave === 'uf' ? 2 : undefined} value=${formEndereco[chave]} onInput=${(e) => setFormEndereco({ ...formEndereco, [chave]: chave === 'uf' ? e.target.value.toUpperCase() : e.target.value })} /></label>`)}
        <footer class="settings-form-footer">
          <button type="button" class="btn btn-outline-secondary" onClick=${() => setEditandoEndereco(false)}>Cancelar</button>
          <button type="submit" class="btn btn-primary" disabled=${salvandoEndereco}>${salvandoEndereco ? 'Salvando...' : 'Salvar endereço'}</button>
        </footer>
      </form>
    </${ModalPadrao}>`;
  };

  const alternarAutomacaoEmail = async (ativo) => {
    setSalvandoAutomacao(true);
    setErro('');
    try {
      const payload = { ...automacaoNotificacoes, email_automatico_ativo: ativo };
      await atualizarAutomacaoNotificacoes(payload);
      setAutomacaoNotificacoes(payload);
      setFeedback(
        ativo
          ? 'Automação de e-mail por etapa ativada.'
          : 'Automação de e-mail por etapa desativada.',
      );
    } catch (error) {
      setErro(error?.message || 'Não foi possível atualizar a automação de notificações.');
    } finally {
      setSalvandoAutomacao(false);
    }
  };

  const alternarLembretesAutomaticos = async (ativo) => {
    setSalvandoAutomacao(true);
    setErro('');
    try {
      const payload = { ...automacaoNotificacoes, lembretes_automaticos_ativos: ativo };
      await atualizarAutomacaoNotificacoes(payload);
      setAutomacaoNotificacoes(payload);
      setFeedback(
        ativo
          ? 'Lembretes automáticos de processos parados ativados.'
          : 'Lembretes automáticos de processos parados desativados.',
      );
    } catch (error) {
      setErro(error?.message || 'Não foi possível atualizar a automação de lembretes.');
    } finally {
      setSalvandoAutomacao(false);
    }
  };

  const renderNotificacoes = () => html`
    <div class="settings-admin-shell">
      <section class="c24-card">
        <header class="c24-card-header">
          <h2>E-mails automáticos por etapa</h2>
        </header>
        <div class="process-cutoff-panel">
          <label class="process-switch-row">
            <input
              type="checkbox"
              checked=${Boolean(automacaoNotificacoes.email_automatico_ativo)}
              disabled=${salvandoAutomacao}
              onChange=${(event) => alternarAutomacaoEmail(event.target.checked)}
            />
            <span class="process-switch-visual"></span>
            <span>
              <strong>Enviar e-mail automaticamente quando o candidato for aprovado</strong>
              <small>
                Reaproveita o mesmo texto que o RH prepara ao aprovar o candidato (mensagem, anexo e
                documentos). O envio manual continua disponível normalmente, mesmo com a automação
                ativada. Desligado por padrão — ative apenas quando o time estiver ciente da mudança.
              </small>
            </span>
          </label>
        </div>
        <p class="settings-notifications-hint">
          Hoje a automação cobre apenas a aprovação, por ser a única etapa com um modelo de mensagem já
          estabelecido no sistema. Outras etapas (reprovação, proposta enviada) podem ser adicionadas no
          futuro, assim como o disparo automático por WhatsApp.
        </p>
      </section>

      <section class="c24-card">
        <header class="c24-card-header">
          <h2>Lembretes e alertas automáticos</h2>
        </header>
        <div class="process-cutoff-panel">
          <label class="process-switch-row">
            <input
              type="checkbox"
              checked=${Boolean(automacaoNotificacoes.lembretes_automaticos_ativos)}
              disabled=${salvandoAutomacao}
              onChange=${(event) => alternarLembretesAutomaticos(event.target.checked)}
            />
            <span class="process-switch-visual"></span>
            <span>
              <strong>Enviar lembrete automático de processos sem movimentação</strong>
              <small>
                Um job interno do backend verifica periodicamente os processos parados (mesma regra do
                alerta de inatividade já existente) e envia um e-mail de aviso ao RH responsável, sem
                repetir o alerta para o mesmo processo em menos de 7 dias. Desligado por padrão — ative
                apenas quando o time estiver ciente da mudança.
              </small>
            </span>
          </label>
        </div>
      </section>
    </div>
  `;

  const alternarTemaAmbiente = () => {
    setTemaAmbiente(definirTema(proximoTema(temaAmbiente)));
  };

  // Chave global: só o Administrador liga ou desliga o guia de ajuda, e vale para todos os perfis.
  const alternarOrientacoesAmbiente = async (ativo) => {
    try {
      await definirOrientacoesAtivas(ativo);
      setFeedback(ativo ? 'Guia de ajuda ativado para todos os perfis.' : 'Guia de ajuda desativado para todos os perfis.');
    } catch (e) {
      setErro(e?.message || 'Não foi possível alterar o guia de ajuda.');
    }
  };

  const escolherAvatarAmbiente = async (avatarId) => {
    setSalvandoAvatar(true);
    setErro('');
    try {
      const novoId = controlador?.estado?.avatarUsuario === avatarId ? '' : avatarId;
      await controlador.atualizarAvatarUsuario(novoId);
      setFeedback(novoId ? 'Avatar atualizado.' : 'Avatar removido — voltando às iniciais.');
    } catch (error) {
      setErro(error?.message || 'Não foi possível atualizar o avatar.');
    } finally {
      setSalvandoAvatar(false);
    }
  };

  const alternarCategoriaNotificacaoAmbiente = (categoriaId, ativo) => {
    const proximas = { ...preferenciasNotificacaoAmbiente, [categoriaId]: ativo };
    setPreferenciasNotificacaoAmbiente(proximas);
    salvarPreferenciasNotificacao(proximas);
  };

  const alterarCorNotificacaoAmbiente = (categoriaId, cor) => {
    setCoresNotificacaoAmbiente(salvarCorNotificacao(categoriaId, cor));
  };

  const salvarSenhaAmbiente = async () => {
    setErroSenhaAmbiente('');
    if (!formSenhaAmbiente.senhaAtual) {
      setErroSenhaAmbiente('Informe sua senha atual.');
      return;
    }
    if (formSenhaAmbiente.novaSenha.length < 8) {
      setErroSenhaAmbiente('A nova senha deve ter pelo menos 8 caracteres.');
      return;
    }
    if (formSenhaAmbiente.novaSenha !== formSenhaAmbiente.confirmarNovaSenha) {
      setErroSenhaAmbiente('A confirmação não corresponde à nova senha.');
      return;
    }
    setSalvandoSenhaAmbiente(true);
    try {
      await controlador.atualizarSenhaUsuario(formSenhaAmbiente.senhaAtual, formSenhaAmbiente.novaSenha);
      setFormSenhaAmbiente({ senhaAtual: '', novaSenha: '', confirmarNovaSenha: '' });
      setFeedback('Senha atualizada.');
    } catch (error) {
      setErroSenhaAmbiente(error?.message || 'Não foi possível atualizar a senha.');
    } finally {
      setSalvandoSenhaAmbiente(false);
    }
  };

  const salvosPerfil = {
    nome: (controlador?.estado?.nomeUsuarioAutenticado || '').trim(),
    sobrenome: (controlador?.estado?.sobrenomeUsuarioAutenticado || '').trim(),
    cargo: (controlador?.estado?.cargoUsuarioAutenticado || '').trim(),
  };
  const perfilSujo = nomeDraft.trim() !== salvosPerfil.nome
    || sobrenomeDraft.trim() !== salvosPerfil.sobrenome
    || cargoDraft.trim() !== salvosPerfil.cargo;

  const descartarPerfilAmbiente = () => {
    setNomeDraft(salvosPerfil.nome);
    setSobrenomeDraft(salvosPerfil.sobrenome);
    setCargoDraft(salvosPerfil.cargo);
    setErrosPerfil({});
  };

  // Um único "Salvar alterações": chama só o endpoint de cada campo que mudou e trata o erro de cada um.
  const salvarPerfilAmbiente = async () => {
    const novos = { nome: nomeDraft.trim(), sobrenome: sobrenomeDraft.trim(), cargo: cargoDraft.trim() };
    if (!novos.nome) {
      setErrosPerfil({ nome: 'Informe o nome.' });
      return;
    }
    const alteracoes = [
      ['nome', 'atualizarNomeUsuario', 'Nome', setNomeDraft],
      ['sobrenome', 'atualizarSobrenomeUsuario', 'Sobrenome', setSobrenomeDraft],
      ['cargo', 'atualizarCargoUsuario', 'Cargo', setCargoDraft],
    ].filter(([campo]) => novos[campo] !== salvosPerfil[campo]);
    setSalvandoPerfil(true);
    setErro('');
    setFeedback('');
    setErrosPerfil({});
    const falhas = {};
    for (const [campo, metodo, , definirDraft] of alteracoes) {
      try {
        await controlador[metodo](novos[campo]);
        definirDraft(novos[campo]);
      } catch (error) {
        falhas[campo] = error?.message || 'Não foi possível salvar.';
      }
    }
    setSalvandoPerfil(false);
    const campos = alteracoes.filter(([campo]) => falhas[campo]).map(([, , rotulo]) => rotulo);
    if (campos.length) {
      setErrosPerfil(falhas);
      setErro(`Não foi possível salvar: ${campos.join(', ')}.`);
    } else {
      setFeedback('Perfil atualizado.');
    }
  };

  const enviarSolicitacaoEmailAmbiente = async () => {
    setSalvandoEmail(true);
    setErro('');
    try {
      await controlador.solicitarAlteracaoEmail(emailDraft.trim());
      setEmailDraft('');
      setFeedback('Sua alteração foi enviada para aprovação do administrador.');
    } catch (error) {
      setErro(error?.message || 'Não foi possível enviar a solicitação de alteração de e-mail.');
    } finally {
      setSalvandoEmail(false);
    }
  };

  const salvarLoginLocalAmbiente = async () => {
    setErro('');
    if (formLoginLocalAmbiente.novaSenha.length < 8) {
      setErro('A nova senha deve ter pelo menos 8 caracteres.');
      return;
    }
    if (formLoginLocalAmbiente.novaSenha !== formLoginLocalAmbiente.confirmarSenha) {
      setErro('A confirmação não corresponde à nova senha.');
      return;
    }
    setSalvandoLoginLocalAmbiente(true);
    try {
      await controlador.ativarLoginLocal(formLoginLocalAmbiente.novaSenha, formLoginLocalAmbiente.confirmarSenha);
      setFormLoginLocalAmbiente({ novaSenha: '', confirmarSenha: '' });
      setMostrarFormLoginLocalAmbiente(false);
      setFeedback(
        `Login local ativado. Seu usuário de acesso é o e-mail ${controlador?.estado?.emailUsuarioAutenticado || 'cadastrado'}.`,
      );
    } catch (error) {
      setErro(error?.message || 'Não foi possível ativar o login local.');
    } finally {
      setSalvandoLoginLocalAmbiente(false);
    }
  };

  const alternarLoginMicrosoftAmbiente = async (ativarMicrosoft) => {
    setErro('');
    setSalvandoProvedorAmbiente(true);
    try {
      await controlador.atualizarProvedorAutenticacao(ativarMicrosoft ? 'microsoft' : 'local');
      setFeedback(ativarMicrosoft ? 'Login pela Microsoft reativado.' : 'Login pela Microsoft desativado.');
    } catch (error) {
      if (!ativarMicrosoft) {
        // Ainda não existe senha local cadastrada — abre o formulário para criar uma antes de desativar.
        setMostrarFormLoginLocalAmbiente(true);
      } else {
        setErro(error?.message || 'Não foi possível reativar o login pela Microsoft.');
      }
    } finally {
      setSalvandoProvedorAmbiente(false);
    }
  };

  const carregarSolicitacoesEmailPendentes = async () => {
    try {
      const resultado = await listarSolicitacoesAlteracaoEmailApi();
      setSolicitacoesEmailPendentes(Array.isArray(resultado?.solicitacoes) ? resultado.solicitacoes : []);
    } catch (error) {
      // Painel de solicitações é complementar — falha ao carregar não deve travar a tela de Usuários.
    }
  };

  const aprovarSolicitacaoEmailAmbiente = async (idSolicitacao) => {
    setDecidindoSolicitacaoEmailId(String(idSolicitacao));
    setErro('');
    try {
      await aprovarSolicitacaoAlteracaoEmailApi(idSolicitacao);
      setFeedback('Alteração de e-mail aprovada.');
      await carregarSolicitacoesEmailPendentes();
    } catch (error) {
      setErro(error?.message || 'Não foi possível aprovar a solicitação.');
    } finally {
      setDecidindoSolicitacaoEmailId('');
    }
  };

  const rejeitarSolicitacaoEmailAmbiente = async (idSolicitacao) => {
    setDecidindoSolicitacaoEmailId(String(idSolicitacao));
    setErro('');
    try {
      await rejeitarSolicitacaoAlteracaoEmailApi(idSolicitacao);
      setFeedback('Alteração de e-mail rejeitada.');
      await carregarSolicitacoesEmailPendentes();
    } catch (error) {
      setErro(error?.message || 'Não foi possível rejeitar a solicitação.');
    } finally {
      setDecidindoSolicitacaoEmailId('');
    }
  };

  const ABAS_AMBIENTE = [
    { id: 'perfil', label: 'Perfil', icon: 'person' },
    ...(controlador.possuiPermissao('ambiente.seguranca') ? [{ id: 'seguranca', label: 'Segurança', icon: 'lock' }] : []),
    { id: 'aparencia', label: 'Aparência', icon: 'tune' },
    { id: 'notificacoes', label: 'Notificações', icon: 'notifications_active' },
  ];

  const renderAmbiente = () => {
    const estadoUsuario = controlador?.estado || {};
    const avatarAtual = estadoUsuario.avatarUsuario || '';
    const avatarLigado = Boolean(avatarAtual) || avatarExpandido;
    const iniciais = `${(nomeDraft || '').trim().charAt(0)}${(sobrenomeDraft || '').trim().charAt(0)}`.toUpperCase() || '?';
    const fotoPerfil = resolverAvatarUrl(avatarAtual);
    const alternarAvatar = (ativo) => {
      if (ativo) setAvatarExpandido(true);
      else {
        setAvatarExpandido(false);
        if (avatarAtual) escolherAvatarAmbiente(avatarAtual);
      }
    };
    const mensagem = erro || feedback;
    return html`
    <${PaginaConsole} espaco14=${true}>
      <${CabecalhoConsole}
        sobretitulo="Console - Administração"
        titulo="Ambiente"
        busca=${estadoUsuario.perfilUsuario === 'operador'
      ? null
      : html`<${BuscaGlobalTopbar} placeholderBusca="Configurações, usuários, permissões e logs" controlador=${controlador} />`}
      />
      <div class="cx-fixo">
        <${AbasConsole}
          variante="sublinhada"
          prefixo="ambiente"
          rotulo="Ambiente"
          itens=${ABAS_AMBIENTE.map((aba) => ({ id: aba.id, rotulo: aba.label, icone: aba.icon }))}
          ativa=${abaAmbiente}
          aoMudar=${setAbaAmbiente}
        />
      </div>
      ${mensagem
      ? html`<div class=${`alert ${erro ? 'alert-danger' : 'alert-success'} c24-feedback cx-fixo`} role=${erro ? 'alert' : 'status'}>${mensagem}</div>`
      : null}

      ${abaAmbiente === 'perfil'
      ? html`
        <div class="cx-ambiente-perfil cx-cresce" role="tabpanel" id=${idPainel('ambiente', 'perfil')} aria-labelledby=${idAba('ambiente', 'perfil')}>
          <${CardDados}
            titulo="Dados pessoais"
            legenda="Tudo em um lugar só: edite os campos e salve uma vez."
            formulario=${true}
            rodape=${html`
              <span class="cx-rodape-espaco"></span>
              <button type="button" class="cx-btn" disabled=${!perfilSujo || salvandoPerfil} onClick=${descartarPerfilAmbiente}>Descartar</button>
              <button type="button" class="cx-btn cx-btn--primario" disabled=${!perfilSujo || salvandoPerfil} onClick=${salvarPerfilAmbiente}>
                ${salvandoPerfil ? html`<span class="cx-spinner" aria-hidden="true"></span>` : html`<${IconeCx} nome="check" />`}${salvandoPerfil ? 'Salvando...' : 'Salvar alterações'}
              </button>`}
          >
            <div class="cx-ambiente-grade">
              <${CampoConsole} rotulo="Nome" erro=${errosPerfil.nome}>
                ${(p) => html`<input ...${p} value=${nomeDraft} maxlength="120" disabled=${salvandoPerfil} onInput=${(e) => setNomeDraft(e.target.value)} />`}
              </${CampoConsole}>
              <${CampoConsole} rotulo="Sobrenome" erro=${errosPerfil.sobrenome}>
                ${(p) => html`<input ...${p} value=${sobrenomeDraft} maxlength="180" disabled=${salvandoPerfil} onInput=${(e) => setSobrenomeDraft(e.target.value)} />`}
              </${CampoConsole}>
              <${CampoConsole} rotulo="Cargo" erro=${errosPerfil.cargo}>
                ${(p) => html`<input ...${p} value=${cargoDraft} maxlength="180" placeholder="Seu cargo" disabled=${salvandoPerfil} onInput=${(e) => setCargoDraft(e.target.value)} />`}
              </${CampoConsole}>
              <${CampoConsole} rotulo="E-mail">
                ${(p) => html`<div class="cx-ambiente-email">
                  <input ...${p} type="email" placeholder="novo-email@exemplo.com" value=${emailDraft} disabled=${salvandoEmail} title=${emailDraft} onInput=${(e) => setEmailDraft(e.target.value)} />
                  <button type="button" class="cx-btn" disabled=${salvandoEmail || !emailDraft.trim()} onClick=${enviarSolicitacaoEmailAmbiente}>
                    ${salvandoEmail ? 'Enviando...' : 'Solicitar alteração'}
                  </button>
                </div>`}
              </${CampoConsole}>
              <div class="cx-ambiente-aviso">
                <${AvisoConsole}>Alterações passam por aprovação do administrador antes de serem aplicadas.</${AvisoConsole}>
              </div>
            </div>
          </${CardDados}>

          <${CardDados}
            titulo="Avatar"
            legenda="Ative para escolher um avatar ilustrado para o seu perfil."
            formulario=${true}
            acoes=${html`<${InterruptorCx} ativo=${avatarLigado} desabilitado=${salvandoAvatar} rotulo="Usar avatar ilustrado" aoMudar=${alternarAvatar} />`}
          >
            <div class="cx-avatar">
              <div class="cx-avatar-previa" aria-hidden="true">
                ${fotoPerfil ? html`<img src=${fotoPerfil} alt="" />` : html`<span>${iniciais}</span>`}
              </div>
              ${avatarLigado
      ? html`
                <p class="cx-avatar-rotulo" id="cx-avatar-rotulo">Escolha um avatar</p>
                <div class="cx-avatar-grade" role="group" aria-labelledby="cx-avatar-rotulo">
                  ${AVATARES_ILUSTRADOS.map((avatar, indice) => html`
                    <button key=${avatar.id} type="button" class="cx-avatar-opcao" aria-label=${`Avatar ${indice + 1}`}
                      aria-pressed=${avatarAtual === avatar.id} disabled=${salvandoAvatar} onClick=${() => escolherAvatarAmbiente(avatar.id)}>
                      <img src=${avatar.url} alt="" loading="lazy" />
                    </button>`)}
                </div>`
      : html`<p class="cx-legenda">Avatar desativado: seu perfil mostra a foto ou as iniciais.</p>`}
            </div>
          </${CardDados}>
        </div>`
      : null}

      <section class=${`c24-card settings-ambiente-panel cx-cresce cx-painel-rolagem ${abaAmbiente === 'perfil' ? 'cx-oculto' : ''}`} role="tabpanel" id=${idPainel('ambiente', abaAmbiente)} aria-labelledby=${idAba('ambiente', abaAmbiente)}>

        ${abaAmbiente === 'seguranca'
      ? html`
              <div class="settings-ambiente-section">
                <h3>Alterar senha</h3>
                <p class="settings-notifications-hint">
                  Válido apenas para usuários com acesso local. Quem entra pela Microsoft gerencia a senha por lá.
                </p>
                ${erroSenhaAmbiente ? html`<div class="alert alert-warning">${erroSenhaAmbiente}</div>` : null}
                <div class="settings-password-grid">
                  <label class="settings-name-field">
                    <span>Senha atual</span>
                    <input
                      class="form-control"
                      type="password"
                      autocomplete="current-password"
                      value=${formSenhaAmbiente.senhaAtual}
                      disabled=${salvandoSenhaAmbiente}
                      onInput=${(event) => setFormSenhaAmbiente({ ...formSenhaAmbiente, senhaAtual: event.target.value })}
                    />
                  </label>
                  <label class="settings-name-field">
                    <span>Nova senha</span>
                    <input
                      class="form-control"
                      type="password"
                      autocomplete="new-password"
                      value=${formSenhaAmbiente.novaSenha}
                      disabled=${salvandoSenhaAmbiente}
                      onInput=${(event) => setFormSenhaAmbiente({ ...formSenhaAmbiente, novaSenha: event.target.value })}
                    />
                  </label>
                  <label class="settings-name-field">
                    <span>Confirmar nova senha</span>
                    <input
                      class="form-control"
                      type="password"
                      autocomplete="new-password"
                      value=${formSenhaAmbiente.confirmarNovaSenha}
                      disabled=${salvandoSenhaAmbiente}
                      onInput=${(event) => setFormSenhaAmbiente({ ...formSenhaAmbiente, confirmarNovaSenha: event.target.value })}
                    />
                  </label>
                </div>
                <button
                  type="button"
                  class="btn btn-primary btn-sm"
                  disabled=${salvandoSenhaAmbiente || !formSenhaAmbiente.senhaAtual || !formSenhaAmbiente.novaSenha}
                  onClick=${salvarSenhaAmbiente}
                >
                  ${salvandoSenhaAmbiente ? 'Salvando...' : 'Alterar senha'}
                </button>
              </div>

              <div class="settings-ambiente-section">
                <div class="settings-ambiente-section-header">
                  <div>
                    <h3>Forma de login</h3>
                    <p class="settings-notifications-hint">
                      Os dois botões abaixo são espelhados: ativar um desativa o outro automaticamente. O login é
                      sempre o seu e-mail cadastrado.
                    </p>
                  </div>
                  <div class="settings-ambiente-section-actions">
                    <button
                      type="button"
                      class="btn btn-outline-secondary btn-sm"
                      onClick=${() => setEditandoLoginAmbiente((valor) => !valor)}
                    >
                      ${editandoLoginAmbiente ? 'Concluir edição' : 'Editar'}
                    </button>
                  </div>
                </div>
                <div class="process-cutoff-panel">
                  <label class="process-switch-row">
                    <input
                      type="checkbox"
                      checked=${controlador?.estado?.provedorAutenticacaoUsuario === 'microsoft'}
                      disabled=${salvandoProvedorAmbiente || !editandoLoginAmbiente}
                      onChange=${(event) => alternarLoginMicrosoftAmbiente(event.target.checked)}
                    />
                    <span class="process-switch-visual"></span>
                    <span>
                      <strong>Entrar pela Microsoft</strong>
                      <small>Login e senha gerenciados pela Microsoft (SSO).</small>
                    </span>
                  </label>
                  <label class="process-switch-row">
                    <input
                      type="checkbox"
                      checked=${controlador?.estado?.provedorAutenticacaoUsuario !== 'microsoft'}
                      disabled=${salvandoProvedorAmbiente || !editandoLoginAmbiente}
                      onChange=${(event) => alternarLoginMicrosoftAmbiente(!event.target.checked)}
                    />
                    <span class="process-switch-visual"></span>
                    <span>
                      <strong>Login com senha</strong>
                      <small>Acesso local com e-mail + senha própria do Conecta.</small>
                    </span>
                  </label>
                </div>

                ${mostrarFormLoginLocalAmbiente
          ? html`
                      <div class="settings-password-grid">
                        <label class="settings-name-field">
                          <span>Nova senha de acesso local</span>
                          <input
                            class="form-control"
                            type="password"
                            autocomplete="new-password"
                            value=${formLoginLocalAmbiente.novaSenha}
                            disabled=${salvandoLoginLocalAmbiente}
                            onInput=${(event) =>
              setFormLoginLocalAmbiente({ ...formLoginLocalAmbiente, novaSenha: event.target.value })}
                          />
                        </label>
                        <label class="settings-name-field">
                          <span>Confirmar nova senha</span>
                          <input
                            class="form-control"
                            type="password"
                            autocomplete="new-password"
                            value=${formLoginLocalAmbiente.confirmarSenha}
                            disabled=${salvandoLoginLocalAmbiente}
                            onInput=${(event) =>
              setFormLoginLocalAmbiente({ ...formLoginLocalAmbiente, confirmarSenha: event.target.value })}
                          />
                        </label>
                      </div>
                      <div class="settings-card-actions settings-card-actions--stack">
                        <button
                          type="button"
                          class="btn btn-primary btn-sm"
                          disabled=${salvandoLoginLocalAmbiente || !formLoginLocalAmbiente.novaSenha}
                          onClick=${salvarLoginLocalAmbiente}
                        >
                          ${salvandoLoginLocalAmbiente ? 'Salvando...' : 'Criar senha local'}
                        </button>
                        <button
                          type="button"
                          class="btn btn-outline-secondary btn-sm"
                          disabled=${salvandoLoginLocalAmbiente}
                          onClick=${() => {
              setMostrarFormLoginLocalAmbiente(false);
              setFormLoginLocalAmbiente({ novaSenha: '', confirmarSenha: '' });
            }}
                        >
                          Cancelar
                        </button>
                      </div>
                    `
          : null}
              </div>
            `
      : null}

        ${abaAmbiente === 'aparencia'
      ? html`
              <div class="settings-ambiente-section">
                <h3>Aparência</h3>
                <div class="process-cutoff-panel">
                  <label class="process-switch-row">
                    <input
                      type="checkbox"
                      checked=${temaAmbiente === 'escuro'}
                      onChange=${alternarTemaAmbiente}
                    />
                    <span class="process-switch-visual"></span>
                    <span>
                      <strong>Modo escuro</strong>
                      <small>Alterna o tema visual do Conecta para todas as telas.</small>
                    </span>
                  </label>
                </div>
              </div>

              $
            `
      : null}

        ${abaAmbiente === 'notificacoes'
      ? html`
              <div class="settings-ambiente-section">
                <h3>Notificações</h3>
                <p class="settings-notifications-hint">
                  Escolha quais categorias aparecem no sino de notificações no topo do Conecta, e personalize a cor de cada uma.
                </p>
                <div class="settings-notif-list">
                  ${categoriasNotificacaoVisiveis().map(
        (categoria) => html`
                      <div class="settings-notif-row" key=${categoria.id}>
                        <label class="process-switch-row settings-notif-toggle">
                          <input
                            type="checkbox"
                            checked=${preferenciasNotificacaoAmbiente[categoria.id] !== false}
                            onChange=${(event) => alternarCategoriaNotificacaoAmbiente(categoria.id, event.target.checked)}
                          />
                          <span class="process-switch-visual"></span>
                          <span>
                            <strong>${categoria.label}</strong>
                            <small>${categoria.descricao}</small>
                          </span>
                        </label>
                        <label class="settings-notif-color" title="Escolher cor desta categoria">
                          <input
                            type="color"
                            value=${coresNotificacaoAmbiente[categoria.id] || categoria.cor}
                            onInput=${(event) => alterarCorNotificacaoAmbiente(categoria.id, event.target.value)}
                          />
                        </label>
                      </div>
                    `,
      )}
                </div>
              </div>
              ${controlador.possuiPermissao('chat.usar') ? html`<${BlocoAvisosChat} controlador=${controlador} />` : null}
            `
      : null}
      </section>
    </${PaginaConsole}>
  `;
  };

  // Logs do sistema e Logs da Monitoria (só Administrador) numa única tela, separados por abas.
  const renderLogsComAbas = () => {
    const temLogsMonitoria = ehAdministrador && controlador.possuiPermissao('monitoria.logs');
    if (!temLogsMonitoria) return renderLogs();
    return html`
      <div class="settings-admin-shell">
        <div class="cfg-subabas" role="tablist" aria-label="Tipo de log">
          ${[['sistema', 'Logs do sistema', 'history_edu'], ['monitoria', 'Logs da Monitoria', 'lock']].map(([id, rotulo, icone]) => html`
            <button key=${id} type="button" role="tab" aria-selected=${subAbaLogs === id} class=${`cfg-subaba ${subAbaLogs === id ? 'is-active' : ''}`} onClick=${() => setSubAbaLogs(id)}>
              <${Icone} name=${icone} /> ${rotulo}
            </button>`)}
        </div>
        ${subAbaLogs === 'monitoria' ? html`<${AbaLogsMonitoria} />` : renderLogs()}
      </div>
    `;
  };

  const renderLogs = () => html`
    <div class="settings-admin-shell">
      <${StatGrid}
        items=${[
      {
        icon: 'today',
        label: 'Ações hoje',
        value: contarPor(logs, (log) => {
          const data = new Date(log.data_hora);
          return !Number.isNaN(data.getTime()) && data.getTime() >= hojeSemHora().getTime();
        }),
        helper: 'Desde 00:00',
        tone: 'blue',
      },
      {
        icon: 'priority_high',
        label: 'Críticas',
        value: contarPor(logs, (log) => inferirCriticidadeLog(log) === 'Crítica'),
        helper: 'Permissões, senha e bloqueios',
        tone: 'yellow',
      },
      {
        icon: 'error',
        label: 'Falhas',
        value: contarPor(logs, (log) => log.sucesso === false),
        helper: 'Eventos sem sucesso',
        tone: 'red',
      },
      {
        icon: 'login',
        label: 'Logins recentes',
        value: contarPor(logs, (log) => normalizarBusca(log.acao).includes('login')),
        helper: 'Entradas e recusas',
        tone: 'green',
      },
    ]}
      />

      <section class="c24-card settings-logs-panel">
        <header class="c24-card-header">
          <div>
            <span class="c24-eyebrow">Auditoria</span>
            <h3>Logs do sistema</h3>
            <p>${logsFiltrados.length} evento(s) encontrados nos filtros atuais.</p>
          </div>
          <div class="settings-card-actions">
            <button type="button" class="btn btn-outline-secondary btn-sm" onClick=${() => carregarAba(abaRenderizada)}>
              <${Icone} name="refresh" /> Atualizar
            </button>
            <button type="button" class="btn btn-primary btn-sm" disabled=${!controlador.possuiPermissao('logs.exportar')} onClick=${exportarLogs}>
              <${Icone} name="download" /> Exportar
            </button>
          </div>
        </header>

        <div class="c24-filter-bar settings-log-filter">
          <${FilterField} label="Busca" icon="search">
            <input
              class="form-control"
              value=${filtrosLogs.busca}
              placeholder="Texto livre"
              onInput=${(event) => {
      setFiltrosLogs({ ...filtrosLogs, busca: event.target.value });
      setPaginaLogs(1);
    }}
            />
          </${FilterField}>
          <${FilterField} label="Módulo">
            <select
              class="form-select"
              value=${filtrosLogs.modulo}
              onChange=${(event) => {
      setFiltrosLogs({ ...filtrosLogs, modulo: event.target.value });
      setPaginaLogs(1);
    }}
            >
              <option value="">Todos</option>
              ${modulosLogs.map((modulo) => html`<option key=${modulo} value=${modulo}>${modulo}</option>`)}
            </select>
          </${FilterField}>
          <${FilterField} label="Ação" icon="bolt">
            <select
              class="form-select"
              value=${filtrosLogs.acao}
              onChange=${(event) => {
      setFiltrosLogs({ ...filtrosLogs, acao: event.target.value });
      setPaginaLogs(1);
    }}
            >
              <option value="">Todas</option>
              ${acoesLogs.map((acao) => html`<option key=${acao} value=${acao}>${acao}</option>`)}
            </select>
          </${FilterField}>
          <${FilterField} label="Usuário" icon="person">
            <input
              class="form-control"
              value=${filtrosLogs.usuario}
              onInput=${(event) => {
      setFiltrosLogs({ ...filtrosLogs, usuario: event.target.value });
      setPaginaLogs(1);
    }}
            />
          </${FilterField}>
          <${FilterField} label="Criticidade" icon="priority_high">
            <select
              class="form-select"
              value=${filtrosLogs.criticidade}
              onChange=${(event) => {
      setFiltrosLogs({ ...filtrosLogs, criticidade: event.target.value });
      setPaginaLogs(1);
    }}
            >
              <option value="">Todas</option>
              <option value="Operacional">Operacional</option>
              <option value="Critica">Crítica</option>
              <option value="Falha">Falha</option>
            </select>
          </${FilterField}>
          <${FilterField} label="Período" icon="calendar_month">
            <select
              class="form-select"
              value=${filtrosLogs.periodo}
              onChange=${(event) => {
      setFiltrosLogs({ ...filtrosLogs, periodo: event.target.value });
      setPaginaLogs(1);
    }}
            >
              <option value="">Todo período</option>
              <option value="hoje">Hoje</option>
              <option value="7d">7 dias</option>
              <option value="30d">30 dias</option>
            </select>
          </${FilterField}>
          <button
            type="button"
            class="btn btn-outline-secondary btn-sm"
            onClick=${() => {
      setFiltrosLogs({ busca: '', modulo: '', acao: '', usuario: '', criticidade: '', status: '', periodo: '' });
      setPaginaLogs(1);
    }}
          >
            Limpar
          </button>
        </div>

        ${paginacaoLogs.itens.length
      ? html`
              <div class="settings-log-list">
                ${paginacaoLogs.itens.map(
        (log) => {
          const aberto = String(logExpandidoId) === String(log.id_log);
          const criticidade = inferirCriticidadeLog(log);
          return html`
                      <article class=${`settings-log-card ${aberto ? 'is-open' : ''}`.trim()} key=${log.id_log}>
                        <button
                          type="button"
                          class="settings-log-summary"
                          onClick=${() => setLogExpandidoId(aberto ? '' : log.id_log)}
                        >
                          <span class="settings-log-time">
                            <strong>${formatarData(log.data_hora)}</strong>
                            <small>${log.modulo || '-'}</small>
                          </span>
                          <span class="settings-log-user">
                            <strong>${log.nome_usuario || '-'}</strong>
                            <small>${log.perfil_nome || log.email_usuario || '-'}</small>
                          </span>
                          <span class="settings-log-action">
                            <strong>${log.acao || '-'}</strong>
                            <small>${`${log.entidade || '-'} ${log.entidade_id || ''}`}</small>
                          </span>
                          <span class="settings-log-badges">
                            <${Badge} label=${criticidade} tone=${obterStatusTone(criticidade)} />
                            <${Badge} label=${log.sucesso === false ? 'Falha' : 'Sucesso'} tone=${log.sucesso === false ? 'danger' : 'success'} />
                            <${Icone} name=${aberto ? 'expand_less' : 'expand_more'} />
                          </span>
                        </button>
                        ${aberto
              ? html`
                              <div class="settings-log-details">
                                <div>
                                  <strong>Antes</strong>
                                  <pre class="settings-log-pre">${formatarPayloadLog(log.valor_anterior)}</pre>
                                </div>
                                <div>
                                  <strong>Depois</strong>
                                  <pre class="settings-log-pre">${formatarPayloadLog(log.valor_novo)}</pre>
                                </div>
                                <div>
                                  <strong>Contexto</strong>
                                  <p>${log.justificativa || 'Sem justificativa registrada.'}</p>
                                  <small>Origem: ${log.origem || '-'}</small>
                                </div>
                              </div>
                            `
              : null}
                      </article>
                    `;
        },
      )}
              </div>
              <${PaginacaoCompacta} paginacao=${paginacaoLogs} onChange=${setPaginaLogs} />
            `
      : html`
              <${EmptyPanel}
                icon="history"
                title="Sem logs"
                text="Nenhum evento de auditoria corresponde aos filtros atuais."
              />
            `}
      </section>
    </div>
  `;

  return html`
    <${PainelRh}
      screenId="screen-settings"
      navAtiva=${telaAtual}
      subtituloMarca="Configurações"
      placeholderBusca="Configurações, usuários, permissões e logs"
      controlador=${controlador}
      mostrarAtalhos=${false}
      buscaGlobal=${abaRenderizada !== 'perfis'}
    >
      ${['usuarios', 'perfis', 'acessos', 'paineis', 'ambiente', 'operacoes'].includes(abaRenderizada) ? null : html`<${PageIntro}
        kicker="Console - Administração"
        title=${abasPermitidas.find((aba) => aba.id === abaRenderizada)?.label || 'Configurações'}
        actions=${abaRenderizada === 'usuarios'
      ? html`
              <button
                type="button"
                class="c24-icon-btn"
                title="Atualizar usuários"
                aria-label="Atualizar usuários"
                disabled=${carregando}
                onClick=${() => carregarAba(abaRenderizada)}
              >
                <${Icone} name="refresh" />
              </button>
              <button
                type="button"
                class="btn btn-primary btn-sm"
                disabled=${!controlador.possuiPermissao('usuarios.criar')}
                onClick=${iniciarNovoUsuario}
              >
                Criar usuário
              </button>
              <${MenuAcoesProcesso}
                label="Ações"
                mostrarLabel=${true}
                icon="expand_more"
                ariaLabel="Ações de usuários"
                triggerClassName="btn btn-outline-secondary btn-sm c24-acoes-trigger"
                acoes=${[
                  ehAdministrador ? { label: 'Transferir supervisão', icon: 'swap_horiz', title: 'Passa os operadores de um supervisor para outro (ex.: férias)', onClick: () => setTransferindoSupervisao(true) } : null,
                  ehAdministrador ? { label: 'Transferir de operação', icon: 'move_up', title: 'Move um Operador ou Supervisor para outra operação', onClick: () => setTransferindoOperacao(true) } : null,
                  { label: 'Cadastro em massa', icon: 'upload_file', title: 'Baixa uma planilha modelo e cadastra vários usuários de uma vez a partir dela', disabled: !controlador.possuiPermissao('usuarios.criar'), onClick: () => setCadastrandoEmMassa(true) },
                  areaAtiva(AREA_PROCESSOS) ? { label: 'Criar usuário rápido', icon: 'person_add', title: 'Criar login (nome, e-mail e senha) para um candidato aprovado fazer treinamento', disabled: !controlador.possuiPermissao('usuarios.criar'), onClick: abrirCriacaoUsuarioRapido } : null,
                ]}
              />
            `
      : null}
      />`}

      ${!['usuarios', 'perfis', 'ambiente', 'operacoes'].includes(abaRenderizada) && erro && !drawerUsuarioAberto ? html`<div class="alert alert-danger c24-feedback">${erro}</div>` : null}
      ${!['usuarios', 'perfis', 'ambiente', 'operacoes'].includes(abaRenderizada) && feedback ? html`<div class="alert alert-success c24-feedback">${feedback}</div>` : null}
      <${ModalCadastroEmMassa}
        aberto=${cadastrandoEmMassa}
        onClose=${() => setCadastrandoEmMassa(false)}
        onFeito=${(r) => { setFeedback(`${(r?.criados || []).length} usuário(s) cadastrado(s) em massa.`); carregarAba('usuarios'); }}
      />
      ${ehAdministrador ? html`
        <${ModalTransferirSupervisao}
          aberto=${transferindoSupervisao}
          onClose=${() => setTransferindoSupervisao(false)}
          onFeito=${() => { setTransferindoSupervisao(false); setFeedback('Supervisão transferida.'); }}
          showToast=${(mensagem, tipo) => (tipo === 'danger' ? setErro(mensagem) : setFeedback(mensagem))}
        />
        <${ModalTransferirOperacao}
          aberto=${transferindoOperacao}
          onClose=${() => setTransferindoOperacao(false)}
          onFeito=${() => { setTransferindoOperacao(false); carregarAba('usuarios'); }}
          showToast=${(mensagem, tipo) => (tipo === 'danger' ? setErro(mensagem) : setFeedback(mensagem))}
        />` : null}
      ${carregando
      ? html`
            <div class="c24-loading-panel">
              <div class="spinner-border text-primary" role="status" aria-hidden="true"></div>
              <div>
                <strong>Carregando configurações</strong>
                <p>Buscando usuários, perfis, regras e logs de auditoria.</p>
              </div>
            </div>
          `
      : !abasPermitidas.length
        ? html`
              <${EmptyPanel}
                icon="lock"
                title="Sem permissão"
                text="Seu perfil não tem acesso a esta área administrativa."
              />
            `
        : abaRenderizada === 'usuarios'
          ? renderUsuarios()
          : abaRenderizada === 'perfis'
            ? renderPerfis()
            : abaRenderizada === 'acessos'
              ? html`<${CentralAcessos} controlador=${controlador} />`
            : abaRenderizada === 'paineis'
              ? html`<${ConfigPaineis} />`
            : abaRenderizada === 'operacoes'
              ? renderOperacoes()
              : abaRenderizada === 'catalogos'
                ? renderCatalogos()
                : abaRenderizada === 'notificacoes'
                  ? renderNotificacoes()
                  : abaRenderizada === 'ambiente'
                    ? renderAmbiente()
                    : abaRenderizada === 'equipes-catalogos'
                      ? html`<${AbaEquipesCatalogos} />`
                      : renderLogsComAbas()}
    </${PainelRh}>
  `;
}

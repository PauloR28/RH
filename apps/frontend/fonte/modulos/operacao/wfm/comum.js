import { html, useCallback, useEffect, useState } from '../../../infraestrutura-react.js?v=20261208-treinamento-provas';
import { lerContextoWfm, listarStatusPresencaWfm } from '../../../services/api/wfm.js?v=20261208-treinamento-provas';

// WFM — peças compartilhadas: contexto do usuário, seletor de operação/mês e formatação.

export function useContextoWfm() {
  const [contexto, setContexto] = useState(null);
  const [erro, setErro] = useState('');
  const [versao, setVersao] = useState(0);
  useEffect(() => {
    let ativo = true;
    lerContextoWfm()
      .then((dados) => { if (ativo) setContexto(dados); })
      .catch((e) => { if (ativo) setErro(e?.message || 'Não foi possível carregar o WFM.'); });
    return () => { ativo = false; };
  }, [versao]);
  const recarregar = useCallback(() => setVersao((v) => v + 1), []);
  return { contexto, erro, recarregar };
}

// Mensagem de falha sempre com o motivo: "Falha ao salvar a escala: Ana já tem 4 escalas...". Nunca só "falha".
export const falhaAo = (acao, erro) => `Falha ao ${acao}: ${erro?.message || 'o servidor não informou o motivo. Tente de novo; se continuar, avise o suporte.'}`;

export function mesAtual() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`;
}

export const DIAS_SEMANA = ['D', 'S', 'T', 'Q', 'Q', 'S', 'S'];

export function infoDia(iso) {
  const [ano, mes, dia] = iso.split('-').map(Number);
  const d = new Date(ano, mes - 1, dia);
  return { dia, semana: DIAS_SEMANA[d.getDay()], fimDeSemana: d.getDay() === 0 || d.getDay() === 6 };
}

export const minutosParaHoras = (min) => `${Math.floor(min / 60)}h${String(min % 60).padStart(2, '0')}`;
// Formato do redesign (DEC-069): "1.234 h 30" — sem segundos, ponto de milhar. Só exibição; exportações seguem como hoje.
export const horasMin = (min) => { const t = Math.round(Number(min) || 0); return `${Math.floor(t / 60).toLocaleString('pt-BR')} h ${String(t % 60).padStart(2, '0')}`; };
export const horasDec = (h) => horasMin((Number(h) || 0) * 60);

export const dataHora = (iso) => (iso ? new Date(iso).toLocaleString('pt-BR') : '');

export function SeletorPeriodo({ contexto, operacao, setOperacao, anoMes, setAnoMes, semMes = false, semOperacao = false, soEscalasAtivas = false }) {
  // Telas sem mês (Jornadas): com uma única operação não há o que escolher.
  if (semMes && (contexto?.operacoes || []).length < 2) return null;
  return html`
    <div class="wfm-filtros">
      ${semOperacao || (contexto?.operacoes || []).filter((o) => !soEscalasAtivas || o.escala_ativa !== false).length < 2 ? null : html`<label class="mon-campo"><span>Escala / operação</span>
        <select class="form-select" value=${operacao} onChange=${(e) => setOperacao(e.target.value)}>
          ${(contexto?.operacoes || []).filter((o) => !soEscalasAtivas || o.escala_ativa !== false).map((o) => html`<option key=${o.chave} value=${o.chave}>${o.nome}</option>`)}
        </select>
      </label>`}
      ${semMes ? null : html`<label class="mon-campo"><span>Mês</span>
        <input class="form-control" type="month" value=${anoMes} onChange=${(e) => e.target.value && setAnoMes(e.target.value)} />
      </label>`}
    </div>`;
}

export const ROTULO_TIPO_EVENTO = {
  FERIADO: 'Feriado',
  DATA_ESPECIAL: 'Data especial',
  DIA_ESPECIAL: 'Dia especial',
  HORARIO_ESPECIAL: 'Horário especial',
};

export const ROTULO_STATUS_PRESENCA = {
  PRESENTE: 'Presente',
  FALTA: 'Falta',
  FALTA_JUSTIFICADA: 'Falta justificada',
  ATESTADO: 'Atestado',
  SERVICO_EXTERNO: 'Serviço Externo',
  DAY_OFF: 'Day Off',
  FOLGA_COMP_BH: 'Folga Compensação (BH)',
  FOLGA: 'Folga',
  FERIAS: 'Férias',
  AFASTAMENTO_INSS: 'Afastamento INSS',
  TURNOVER: 'Turnover',
};

// Status desconhecido (ex.: o servidor passou a aceitar um novo e a tela ainda não) nunca derruba a tela: mostra o código legível.
const legivel = (codigo) => String(codigo || '').toLowerCase().replace(/_/g, ' ').replace(/^./, (c) => c.toUpperCase());
export const rotuloPresenca = (status) => ROTULO_STATUS_PRESENCA[status] || legivel(status);
export const siglaPresenca = (status) => SIGLA_PRESENCA[status] || String(status || '').slice(0, 2).toUpperCase();

export const SIGLA_PRESENCA = { PRESENTE: 'P', FALTA: 'F', FALTA_JUSTIFICADA: 'FJ', ATESTADO: 'AT', SERVICO_EXTERNO: 'SE', DAY_OFF: 'DO', FOLGA_COMP_BH: 'FB', FOLGA: 'FL', FERIAS: 'FE', AFASTAMENTO_INSS: 'INSS', TURNOVER: 'TO' };

// Status de presença da operação (V078): sistema + personalizados, vindos do servidor. Sem resposta (servidor antigo, erro),
// valem as constantes acima. `categoria` diz como o status entra nas contas: TO e "fora do cálculo" saem do "X de Y".
const CATEGORIA_SISTEMA = { PRESENTE: 'PRESENTE', SERVICO_EXTERNO: 'PRESENTE', FALTA: 'FALTA', FALTA_JUSTIFICADA: 'JUSTIFICADA', ATESTADO: 'JUSTIFICADA', DAY_OFF: 'AUSENCIA_PLANEJADA', FOLGA_COMP_BH: 'AUSENCIA_PLANEJADA', FOLGA: 'AUSENCIA_PLANEJADA', FERIAS: 'AUSENCIA_PLANEJADA', AFASTAMENTO_INSS: 'AUSENCIA_PLANEJADA', TURNOVER: 'FORA_CALCULO' };
const STATUS_PADRAO = Object.keys(SIGLA_PRESENCA).map((codigo) => ({ codigo, sigla: SIGLA_PRESENCA[codigo], rotulo: ROTULO_STATUS_PRESENCA[codigo], categoria: CATEGORIA_SISTEMA[codigo], sistema: true, ativo: true }));

export function useStatusPresenca(operacao) {
  const [itens, setItens] = useState(STATUS_PADRAO);
  useEffect(() => {
    let ativo = true;
    setItens(STATUS_PADRAO);
    if (operacao) {
      listarStatusPresencaWfm(operacao)
        .then((r) => { if (ativo && Array.isArray(r?.itens) && r.itens.length) setItens(r.itens); })
        .catch(() => {});
    }
    return () => { ativo = false; };
  }, [operacao]);
  return catalogoPresenca(itens);
}

// Mesmas consultas do hook, a partir de uma lista já carregada (ex.: o Painel do dia lê a lista junto com o dia).
export function catalogoPresenca(lista) {
  const itens = Array.isArray(lista) && lista.length ? lista : STATUS_PADRAO;
  const porCodigo = Object.fromEntries(itens.map((s) => [s.codigo, s]));
  return {
    // Para lançar: só os ativos (um personalizado desativado continua aparecendo nos dias já lançados).
    lancaveis: itens.filter((s) => s.ativo !== false),
    sigla: (c) => porCodigo[c]?.sigla || siglaPresenca(c),
    rotulo: (c) => porCodigo[c]?.rotulo || rotuloPresenca(c),
    categoria: (c) => porCodigo[c]?.categoria || CATEGORIA_SISTEMA[c] || '',
    foraDoCalculo: (c) => (porCodigo[c]?.categoria || CATEGORIA_SISTEMA[c]) === 'FORA_CALCULO',
    // Igual ao servidor: conta como presente o PRESENTE e o personalizado da categoria Presente (Serviço Externo não entra).
    presente: (c) => c === 'PRESENTE' || (!!porCodigo[c] && !porCodigo[c].sistema && porCodigo[c].categoria === 'PRESENTE'),
  };
}

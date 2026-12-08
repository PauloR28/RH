import { html, useEffect, useMemo, useRef, useState } from '../../infraestrutura-react.js?v=20261208-treinamento-provas';
import { formatarDocumentoRichText } from '../../regras-prova.js?v=20261208-treinamento-provas';
import {
  baixarModeloModulo,
  criarTreinamentoWizard,
  uploadAnexoTreinamento,
  uploadSlideTreinamento,
  uploadVideoModulo,
  validarModuloJson,
  alternarDownloadAnexo,
} from '../../servico-api.js?v=20261208-treinamento-provas';
import { listarOperacoes } from '../../services/api/operations.js?v=20261208-treinamento-provas';
import {
  atualizarTrilhaOnboarding,
  buscarParticipantesTreinamento,
  lerTrilhaOnboarding,
  listarOperacoesParaTreinamento,
  uploadImagemSecaoModulo,
} from '../../services/api/onboarding.js?v=20261208-treinamento-provas';
import { LoadingState, MinistrantePicker, PainelRh } from '../../ui/componentes-compartilhados.js?v=20261208-treinamento-provas';
import { IconeSvg } from '../../ui/icone.js?v=20261208-treinamento-provas';
import { corTreinamento } from './apresentacao.js?v=20261208-chamada-escala';

function limparHtmlVazioModulo(valor) {
  const conteudo = String(valor || '').trim();
  if (!conteudo || /^((<div><br><\/div>)|(<br\s*\/?>)|(&nbsp;)|\s)+$/i.test(conteudo)) {
    return '';
  }
  return conteudo;
}

// Editor rico do texto de módulo/seção (Correções.txt, 17/set/2026): mesma base
// (document.execCommand) do editor do Mural — ver ui/components/mural-editor.js —
// mas com o conjunto de botões pedido aqui (negrito, itálico, tachado, listas,
// cor da letra, tamanho). Componente próprio em vez de generalizar o do Mural
// para não mexer numa tela já validada com o RH.
function EditorRicoModulo({ valor, onChange, placeholder }) {
  const editorRef = useRef(null);
  const ultimoValorEmitido = useRef(null);

  useEffect(() => {
    if (!editorRef.current) return;
    if (valor === ultimoValorEmitido.current) return;
    if (editorRef.current.innerHTML !== (valor || '')) {
      editorRef.current.innerHTML = valor || '';
    }
  }, [valor]);

  const sincronizarConteudo = () => {
    if (!editorRef.current) return;
    const conteudo = limparHtmlVazioModulo(editorRef.current.innerHTML);
    ultimoValorEmitido.current = conteudo;
    onChange(conteudo);
  };

  const aplicarComando = (comando, argumento = null) => (event) => {
    event.preventDefault();
    if (!editorRef.current) return;
    editorRef.current.focus();
    formatarDocumentoRichText(comando, argumento);
    sincronizarConteudo();
  };

  return html`
    <div class="rh-editor-card">
      <div class="rh-editor-toolbar">
        <button type="button" tabIndex="-1" class="rh-editor-toolbar-btn" title="Negrito" onMouseDown=${aplicarComando('bold')}>
          <strong>B</strong>
        </button>
        <button type="button" tabIndex="-1" class="rh-editor-toolbar-btn" title="Itálico" onMouseDown=${aplicarComando('italic')}>
          <em>I</em>
        </button>
        <button type="button" tabIndex="-1" class="rh-editor-toolbar-btn" title="Tachado" onMouseDown=${aplicarComando('strikeThrough')}>
          <s>S</s>
        </button>
        <span class="rh-editor-toolbar-divider" aria-hidden="true"></span>
        <button type="button" tabIndex="-1" class="rh-editor-toolbar-btn" title="Lista com marcadores" onMouseDown=${aplicarComando('insertUnorderedList')}>
          <span class="material-symbols-outlined">${IconeSvg('format_list_bulleted')}</span>
        </button>
        <button type="button" tabIndex="-1" class="rh-editor-toolbar-btn" title="Lista numerada" onMouseDown=${aplicarComando('insertOrderedList')}>
          <span class="material-symbols-outlined">${IconeSvg('format_list_numbered')}</span>
        </button>
        <span class="rh-editor-toolbar-divider" aria-hidden="true"></span>
        <label class="rh-editor-toolbar-btn" title="Cor da letra" onMouseDown=${(event) => event.preventDefault()}>
          <span class="material-symbols-outlined">${IconeSvg('format_color_text')}</span>
          <input
            type="color"
            tabIndex="-1"
            style=${{ width: 0, height: 0, opacity: 0, position: 'absolute' }}
            onInput=${(event) => {
              if (!editorRef.current) return;
              editorRef.current.focus();
              formatarDocumentoRichText('foreColor', event.target.value);
              sincronizarConteudo();
            }}
          />
        </label>
        <select
          class="rh-editor-font-size"
          title="Tamanho da fonte"
          value=""
          onChange=${(event) => {
            const tamanho = event.target.value;
            if (!tamanho || !editorRef.current) return;
            editorRef.current.focus();
            formatarDocumentoRichText('fontSize', tamanho);
            sincronizarConteudo();
            event.target.value = '';
          }}
        >
          <option value="">Tamanho</option>
          <option value="2">12</option>
          <option value="3">14</option>
          <option value="4">16</option>
          <option value="5">18</option>
          <option value="6">24</option>
        </select>
      </div>
      <div
        ref=${editorRef}
        class="form-control word-editor"
        contentEditable="true"
        data-placeholder=${placeholder || ''}
        spellcheck="true"
        suppressContentEditableWarning=${true}
        data-gramm="false"
        data-gramm_editor="false"
        data-enable-grammarly="false"
        onInput=${sincronizarConteudo}
        onBlur=${sincronizarConteudo}
      ></div>
    </div>
  `;
}

const CATEGORIAS_TREINAMENTO = ['LGPD', 'Segurança da Informação', 'Tecnologia', 'Operações', 'Onboarding', 'Outro'];
const MODALIDADES_TREINAMENTO = [
  { value: '', label: 'Não definida' },
  { value: 'presencial', label: 'Presencial' },
  { value: 'virtual', label: 'Virtual' },
  { value: 'hibrido', label: 'Híbrido' },
];
const TIPOS_CONTEUDO = [
  { value: '', label: 'Somente texto/checklist' },
  { value: 'video', label: 'Vídeo' },
  { value: 'texto', label: 'Texto' },
  { value: 'slide', label: 'Slide' },
  { value: 'link', label: 'Link (ex.: intranet/SharePoint)' },
];

const TEXTO_ENCERRAMENTO_PADRAO =
  'Chegamos ao final deste treinamento. Agradecemos sua participação e atenção — o conteúdo ' +
  'apresentado é parte importante do seu desenvolvimento e do trabalho realizado no dia a dia. ' +
  'Em caso de dúvidas sobre o que foi tratado, procure seu supervisor ou o RH.';

const TERMO_LGPD_ANEXO =
  'Ao liberar este documento para download pelos alunos do treinamento, declaro que: (1) o arquivo ' +
  'não contém dados sensíveis, pessoais ou confidenciais da empresa em desacordo com a LGPD; ' +
  '(2) sou responsável pelo conteúdo publicado; (3) esta ação será registrada, com meu usuário e o ' +
  'horário, para fins de auditoria.';

const OCORRENCIA_INICIAL = {
  data_prevista: '',
  sem_horario_definido: false,
  local: '',
  ministrante: '',
  ministrante_email: '',
  duracao_minutos: 60,
  enviar_lembrete_calendario: false,
};

const DURACOES_OCORRENCIA = [
  { value: 10, label: '10min' },
  { value: 20, label: '20min' },
  { value: 30, label: '30min' },
  { value: 60, label: '1h' },
  { value: 90, label: '1h30' },
  { value: 120, label: '2h' },
];
const MODULO_INICIAL = {
  titulo: '',
  subtitulo: '',
  descricao: '',
  texto_principal: '',
  obrigatorio: true,
  tipo_conteudo: '',
  conteudo_url: '',
  dica_texto: '',
  tabela: null,
  saiba_mais: [],
  secoes: [],
  anexos: [],
  apenas_documento: false,
  _videoFile: null,
};

// Prova do módulo (V092): o servidor valida de novo e guarda cada alteração como uma versão nova.
const QUESTAO_INICIAL = { enunciado: '', pontos: 1, alternativas: ['', ''], correta: 0 };
const PROVA_INICIAL = { tem: true, nota_minima: 7, tempo_minutos: 30, questoes: [QUESTAO_INICIAL] };

const SAIBA_MAIS_ITEM_INICIAL = { tipo: 'dica', texto: '', url: '' };
const SECAO_MODULO_INICIAL = { subtitulo: '', texto: '', dica: '', link: '', imagens: [] };
const MAX_IMAGENS_SECAO = 4;

// Marcada, mas sem nenhum enunciado nem alternativa preenchidos: o módulo é salvo como sem prova.
const provaVazia = (prova) => prova.questoes.every((q) => !q.enunciado.trim() && q.alternativas.every((texto) => !texto.trim()));

function erroDasProvas(itens) {
  const modulo = itens.find(({ prova }) => prova?.tem && !provaVazia(prova) && (
    prova.nota_minima === '' || !(Number(prova.tempo_minutos) >= 1) || !prova.questoes.length
    || !prova.questoes.some((q) => Number(q.pontos) > 0)
    || prova.questoes.some((q) => !q.enunciado.trim() || q.pontos === '' || q.alternativas.some((texto) => !texto.trim()))
  ));
  return modulo
    ? `Complete a prova do módulo "${modulo.titulo}": nota mínima, tempo, enunciados, alternativas e pontos.`
    : '';
}

// Chave usada para passar o id da trilha a editar para esta tela (mesmo
// padrão de CHAVE_PROCESSO_DETALHE em features/processos/state.js) — setada
// por abrirEdicaoTrilha em treinamentos/index.js antes de navegar para cá.
export const CHAVE_TRILHA_EDICAO = 'rh_trilha_edicao_atual';

// Converte a trilha carregada da API (GET /onboarding/trilhas/{id}) para o
// formato interno do formulário do wizard, reaproveitando a mesma UI rica de
// criação para editar (Correções.txt: conteúdo do módulo — texto/imagem
// intercalados, Dica, Saiba+, tabela — precisa ficar visível e editável).
function mapearTrilhaParaFormulario(trilha) {
  const itens = (trilha.itens || []).map((item) => ({
    id_item: item.id_item || null,
    titulo: item.titulo || '',
    subtitulo: item.subtitulo || '',
    descricao: item.descricao || '',
    texto_principal: item.texto_principal || '',
    obrigatorio: item.obrigatorio !== false,
    tipo_conteudo: item.tipo_conteudo || '',
    conteudo_url: item.conteudo_url || '',
    dica_texto: item.dica_texto || '',
    tabela: item.tabela || null,
    saiba_mais: Array.isArray(item.saiba_mais) ? item.saiba_mais : [],
    secoes: normalizarSecoesImportadas(item.secoes),
    anexos: [],
    apenas_documento: !!item.apenas_documento,
    anexos_salvos: (trilha.anexos || []).filter((anexo) => anexo.trilha_item_id === item.id_item),
    _videoFile: null,
    video_nome_original: item.video_nome_original || '',
    prova: item.prova && !item.prova.tem ? { ...PROVA_INICIAL, tem: false } : item.prova,
  }));
  return {
    nome: trilha.nome || '',
    descricao: trilha.descricao || '',
    categoria: trilha.categoria || 'Onboarding',
    id_operacao: trilha.id_operacao ? String(trilha.id_operacao) : '',
    modalidade: trilha.modalidade || '',
    local_padrao: trilha.local_padrao || '',
    ministrante_padrao: trilha.ministrante_padrao || '',
    ministrante_padrao_email: trilha.ministrante_padrao_email || '',
    tipo_obrigatorio: !!trilha.tipo_obrigatorio,
    ocorrencias: [{ ...OCORRENCIA_INICIAL }],
    participantes: [],
    participantes_usuarios: [],
    operacoes_participantes: [],
    itens: itens.length ? itens : [{ ...MODULO_INICIAL }],
    pptxFile: null,
    texto_encerramento: trilha.texto_encerramento || TEXTO_ENCERRAMENTO_PADRAO,
  };
}

// Textos do molde ("Ex: ...") não são conteúdo real: importar o molde sem editar
// não pode sobrescrever o que já foi digitado na Etapa 1 (QA T2-TRE-01).
function dataOcorrenciaIso(valor) {
  const data = new Date(valor);
  if (!valor) return null;
  if (Number.isNaN(data.getTime())) {
    throw new Error('Data ou horário inválido na Etapa 1.');
  }
  return data.toISOString();
}

function textoRealDoJson(valor) {
  const texto = String(valor ?? '').trim();
  return /^ex\s*[:.]/i.test(texto) ? '' : texto;
}

const FORM_INICIAL = {
  nome: '',
  descricao: '',
  categoria: 'Onboarding',
  id_operacao: '',
  modalidade: '',
  local_padrao: '',
  ministrante_padrao: '',
  ministrante_padrao_email: '',
  tipo_obrigatorio: false,
  ocorrencias: [],
  participantes: [],
  participantes_usuarios: [],
  operacoes_participantes: [],
  itens: [{ ...MODULO_INICIAL }],
  pptxFile: null,
  texto_encerramento: TEXTO_ENCERRAMENTO_PADRAO,
};

const ETAPAS = [
  ['1', 'Dados do Treinamento'],
  ['2', 'Montar Treinamento'],
  ['3', 'Módulos'],
  ['4', 'Encerramento'],
  ['5', 'Revisão e Publicação'],
];

function gerarId() {
  return Math.random().toString(36).slice(2);
}

// JSON traz `imagens` como lista de URLs (string); no estado local do wizard
// cada imagem vira { tipo: 'link', valor } ou { tipo: 'upload', file, nome } —
// ver adicionarImagemLinkSecao/adicionarImagemUploadSecao.
function normalizarSecoesImportadas(secoes) {
  return (Array.isArray(secoes) ? secoes : []).map((secao) => ({
    subtitulo: secao?.subtitulo || '',
    texto: secao?.texto || '',
    dica: secao?.dica || '',
    link: secao?.link || '',
    imagens: (Array.isArray(secao?.imagens) ? secao.imagens : [])
      .filter((url) => typeof url === 'string' && url.trim())
      .map((url) => ({ tipo: 'link', valor: url })),
  }));
}

export function TelaCriarTreinamento({ controlador }) {
  const [idTrilhaEdicao] = useState(() => sessionStorage.getItem(CHAVE_TRILHA_EDICAO) || '');
  const modoEdicao = !!idTrilhaEdicao;

  const [etapaAtual, setEtapaAtual] = useState(1);
  const [formulario, setFormulario] = useState(FORM_INICIAL);
  const [operacoes, setOperacoes] = useState([]);
  const [erro, setErro] = useState('');
  const [salvando, setSalvando] = useState(false);
  const [progressoPublicacao, setProgressoPublicacao] = useState('');
  // Treinamento já criado nesta tela (um envio falhou): repetir atualiza o mesmo, nunca cria outro.
  const [idCriado, setIdCriado] = useState('');

  const [trilhaOriginal, setTrilhaOriginal] = useState(null);
  const [carregandoEdicao, setCarregandoEdicao] = useState(modoEdicao);

  useEffect(() => {
    if (!modoEdicao) return;
    lerTrilhaOnboarding(idTrilhaEdicao)
      .then((dados) => {
        setTrilhaOriginal(dados);
        setFormulario(mapearTrilhaParaFormulario(dados));
      })
      .catch((error) => setErro(error?.message || 'Não foi possível carregar o treinamento para edição.'))
      .finally(() => setCarregandoEdicao(false));
  }, [modoEdicao, idTrilhaEdicao]);

  const [buscaParticipante, setBuscaParticipante] = useState('');
  const [resultadosBusca, setResultadosBusca] = useState({ candidatos: [], usuarios: [] });
  const [operacoesTreinamento, setOperacoesTreinamento] = useState([]);
  const [operacaoParaAdicionar, setOperacaoParaAdicionar] = useState('');
  const [buscandoParticipantes, setBuscandoParticipantes] = useState(false);

  const [modalTermoAberto, setModalTermoAberto] = useState(null); // { moduloIndex, anexoId }
  const [importandoTreinamento, setImportandoTreinamento] = useState(false);
  const [avisoImportacao, setAvisoImportacao] = useState('');
  const [moduloSelecionado, setModuloSelecionado] = useState(0);
  const [abaModulo, setAbaModulo] = useState('conteudo');
  const [abaFinal, setAbaFinal] = useState('provas');

  useEffect(() => {
    listarOperacoes()
      .then((dados) => setOperacoes(Array.isArray(dados) ? dados : []))
      .catch(() => {});
    listarOperacoesParaTreinamento()
      .then((dados) => setOperacoesTreinamento(Array.isArray(dados) ? dados : []))
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (!buscaParticipante.trim()) {
      setResultadosBusca({ candidatos: [], usuarios: [] });
      return undefined;
    }
    setBuscandoParticipantes(true);
    const timer = setTimeout(() => {
      buscarParticipantesTreinamento(buscaParticipante.trim())
        .then((dados) =>
          setResultadosBusca({
            candidatos: Array.isArray(dados?.candidatos) ? dados.candidatos : [],
            usuarios: Array.isArray(dados?.usuarios) ? dados.usuarios : [],
          }),
        )
        .catch(() => setResultadosBusca({ candidatos: [], usuarios: [] }))
        .finally(() => setBuscandoParticipantes(false));
    }, 350);
    return () => clearTimeout(timer);
  }, [buscaParticipante]);

  const atualizarCampo = (campo, valor) => setFormulario((atual) => ({ ...atual, [campo]: valor }));

  // -- Etapa 1: ocorrências e participantes -------------------------------

  const atualizarOcorrencia = (index, campo, valor) => {
    setFormulario((atual) => ({
      ...atual,
      ocorrencias: atual.ocorrencias.map((item, idx) => (idx === index ? { ...item, [campo]: valor } : item)),
    }));
  };

  const adicionarOcorrencia = () => {
    setFormulario((atual) => ({
      ...atual,
      ocorrencias: [
        ...atual.ocorrencias,
        { ...OCORRENCIA_INICIAL, ministrante: atual.ministrante_padrao, ministrante_email: atual.ministrante_padrao_email },
      ],
    }));
  };

  const removerOcorrencia = (index) => {
    setFormulario((atual) => ({
      ...atual,
      ocorrencias: atual.ocorrencias.filter((_, idx) => idx !== index),
    }));
  };

  const adicionarParticipante = (candidato) => {
    setFormulario((atual) =>
      atual.participantes.some((item) => item.id_registro === candidato.id_registro)
        ? atual
        : { ...atual, participantes: [...atual.participantes, candidato] },
    );
    setBuscaParticipante('');
    setResultadosBusca({ candidatos: [], usuarios: [] });
  };

  const removerParticipante = (idRegistro) => {
    setFormulario((atual) => ({
      ...atual,
      participantes: atual.participantes.filter((item) => item.id_registro !== idRegistro),
    }));
  };

  const adicionarUsuarioParticipante = (usuario) => {
    setFormulario((atual) =>
      atual.participantes_usuarios.some((item) => item.id_usuario === usuario.id_usuario)
        ? atual
        : { ...atual, participantes_usuarios: [...atual.participantes_usuarios, usuario] },
    );
    setBuscaParticipante('');
    setResultadosBusca({ candidatos: [], usuarios: [] });
  };

  const removerUsuarioParticipante = (idUsuario) => {
    setFormulario((atual) => ({
      ...atual,
      participantes_usuarios: atual.participantes_usuarios.filter((item) => item.id_usuario !== idUsuario),
    }));
  };

  const adicionarOperacaoParticipante = () => {
    const operacao = operacoesTreinamento.find((item) => item.chave === operacaoParaAdicionar);
    if (!operacao) return;
    setFormulario((atual) =>
      atual.operacoes_participantes.some((item) => item.chave === operacao.chave)
        ? atual
        : { ...atual, operacoes_participantes: [...atual.operacoes_participantes, operacao] },
    );
    setOperacaoParaAdicionar('');
  };

  const removerOperacaoParticipante = (chave) => {
    setFormulario((atual) => ({
      ...atual,
      operacoes_participantes: atual.operacoes_participantes.filter((item) => item.chave !== chave),
    }));
  };

  const totalParticipantesSelecionados =
    formulario.participantes.length +
    formulario.participantes_usuarios.length +
    formulario.operacoes_participantes.length;
  const resumoParticipantes = () => {
    const partes = [];
    if (formulario.participantes.length) partes.push(`${formulario.participantes.length} candidato(s)`);
    if (formulario.participantes_usuarios.length) partes.push(`${formulario.participantes_usuarios.length} usuário(s)`);
    if (formulario.operacoes_participantes.length) {
      const total = formulario.operacoes_participantes.reduce((soma, item) => soma + Number(item.total_usuarios || 0), 0);
      partes.push(`${formulario.operacoes_participantes.length} operação(ões) · ${total} usuário(s)`);
    }
    return partes.join(' + ') || '0';
  };

  // -- Etapa 3: módulos -----------------------------------------------------

  const atualizarModulo = (index, campo, valor) => {
    setFormulario((atual) => ({
      ...atual,
      itens: atual.itens.map((item, idx) => (idx === index ? { ...item, [campo]: valor } : item)),
    }));
  };

  const adicionarModulo = () => {
    setFormulario((atual) => ({ ...atual, itens: [...atual.itens, { ...MODULO_INICIAL }] }));
  };

  const removerModulo = (index) => {
    setFormulario((atual) => ({ ...atual, itens: atual.itens.filter((_, idx) => idx !== index) }));
  };

  const moverModulo = (index, direcao) => {
    setFormulario((atual) => {
      const novoIndex = index + direcao;
      if (novoIndex < 0 || novoIndex >= atual.itens.length) return atual;
      const itens = [...atual.itens];
      const [item] = itens.splice(index, 1);
      itens.splice(novoIndex, 0, item);
      return { ...atual, itens };
    });
  };

  const handleUploadJsonModulo = async (event) => {
    const arquivo = event.target.files?.[0];
    event.target.value = '';
    if (!arquivo) return;
    setErro('');
    try {
      const texto = await arquivo.text();
      const modulo = JSON.parse(texto);
      const validado = await validarModuloJson(modulo);
      setFormulario((atual) => ({
        ...atual,
        itens: [
          ...atual.itens,
          {
            ...MODULO_INICIAL,
            ...validado.modulo,
            tabela: validado.modulo.tabela || null,
            saiba_mais: validado.modulo.saiba_mais || [],
            secoes: normalizarSecoesImportadas(validado.modulo.secoes),
            anexos: [],
          },
        ],
      }));
    } catch (error) {
      setErro(
        error?.message ||
          'O arquivo JSON enviado não é válido ou não bate com o schema esperado (ver "Baixar modelo JSON").',
      );
    }
  };

  const handleBaixarModeloJson = async () => {
    try {
      const { blob } = await baixarModeloModulo();
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = 'modelo-modulo-treinamento.json';
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
    } catch (error) {
      setErro(error?.message || 'Não foi possível baixar o modelo JSON.');
    }
  };

  // -- Etapa 2: importar o treinamento completo via JSON ---------------------

  const handleBaixarModeloTreinamentoCompleto = async () => {
    try {
      const { blob } = await baixarModeloModulo();
      const moduloExemplo = JSON.parse(await blob.text());
      const modeloCompleto = {
        nome: 'Ex: Nome do treinamento (opcional — mantém o que já foi preenchido na Etapa 1 se deixar em branco)',
        descricao: 'Ex: Objetivo do treinamento (opcional).',
        categoria: 'Onboarding',
        modalidade: '',
        tipo_obrigatorio: false,
        texto_encerramento: TEXTO_ENCERRAMENTO_PADRAO,
        itens: [moduloExemplo],
      };
      const conteudo = JSON.stringify(modeloCompleto, null, 2);
      const url = URL.createObjectURL(new Blob([conteudo], { type: 'application/json' }));
      const link = document.createElement('a');
      link.href = url;
      link.download = 'modelo-treinamento-completo.json';
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
    } catch (error) {
      setErro(error?.message || 'Não foi possível baixar o modelo JSON do treinamento completo.');
    }
  };

  const handleUploadJsonTreinamentoCompleto = async (event) => {
    const arquivo = event.target.files?.[0];
    event.target.value = '';
    if (!arquivo) return;
    setErro('');
    setImportandoTreinamento(true);
    try {
      const dados = JSON.parse(await arquivo.text());
      const itensBrutos = Array.isArray(dados.itens) ? dados.itens : [];
      if (!itensBrutos.length) {
        throw new Error('O JSON do treinamento completo precisa ter ao menos um módulo em "itens".');
      }
      const itensValidados = [];
      for (const itemBruto of itensBrutos) {
        const validado = await validarModuloJson(itemBruto);
        itensValidados.push({
          ...MODULO_INICIAL,
          ...validado.modulo,
          tabela: validado.modulo.tabela || null,
          saiba_mais: validado.modulo.saiba_mais || [],
          secoes: normalizarSecoesImportadas(validado.modulo.secoes),
          anexos: [],
        });
      }
      const nomeJson = textoRealDoJson(dados.nome);
      const descricaoJson = textoRealDoJson(dados.descricao);
      const nomeFinal = nomeJson || formulario.nome.trim();
      setFormulario((atual) => ({
        ...atual,
        nome: nomeJson || atual.nome,
        descricao: descricaoJson || atual.descricao,
        categoria: CATEGORIAS_TREINAMENTO.includes(dados.categoria) ? dados.categoria : atual.categoria,
        modalidade: dados.modalidade !== undefined ? String(dados.modalidade || '') : atual.modalidade,
        tipo_obrigatorio: dados.tipo_obrigatorio !== undefined ? !!dados.tipo_obrigatorio : atual.tipo_obrigatorio,
        texto_encerramento:
          dados.texto_encerramento !== undefined && textoRealDoJson(dados.texto_encerramento)
            ? String(dados.texto_encerramento)
            : atual.texto_encerramento,
        itens: itensValidados,
      }));
      const avisos = [`${itensValidados.length} módulo(s) importado(s).`];
      if (!nomeFinal) {
        setAvisoImportacao(avisos.join(' '));
        setErro('Módulos importados. Informe agora o nome do treinamento para continuar.');
        setEtapaAtual(1);
        return;
      }
      setAvisoImportacao(avisos.join(' '));
      setEtapaAtual(3);
    } catch (error) {
      setErro(error?.message || 'O arquivo JSON do treinamento completo não é válido (ver "Baixar molde").');
    } finally {
      setImportandoTreinamento(false);
    }
  };

  // -- Etapa 3: "Saiba +" e documentos por módulo -----------------------------

  const adicionarSaibaMaisModulo = (moduloIndex) => {
    setFormulario((atual) => ({
      ...atual,
      itens: atual.itens.map((item, idx) =>
        idx === moduloIndex ? { ...item, saiba_mais: [...(item.saiba_mais || []), { ...SAIBA_MAIS_ITEM_INICIAL }] } : item,
      ),
    }));
  };

  const atualizarSaibaMaisModulo = (moduloIndex, itemIndex, campo, valor) => {
    setFormulario((atual) => ({
      ...atual,
      itens: atual.itens.map((item, idx) =>
        idx === moduloIndex
          ? {
              ...item,
              saiba_mais: (item.saiba_mais || []).map((entrada, idxEntrada) =>
                idxEntrada === itemIndex ? { ...entrada, [campo]: valor } : entrada,
              ),
            }
          : item,
      ),
    }));
  };

  const removerSaibaMaisModulo = (moduloIndex, itemIndex) => {
    setFormulario((atual) => ({
      ...atual,
      itens: atual.itens.map((item, idx) =>
        idx === moduloIndex
          ? { ...item, saiba_mais: (item.saiba_mais || []).filter((_, idxEntrada) => idxEntrada !== itemIndex) }
          : item,
      ),
    }));
  };

  // Seções de conteúdo (subtítulos + imagens ao longo do módulo — diferente
  // do vídeo, que é um único arquivo por módulo, aqui pode haver zero, uma ou
  // várias imagens, espalhadas em vários subtítulos).
  const adicionarSecaoModulo = (moduloIndex) => {
    setFormulario((atual) => ({
      ...atual,
      itens: atual.itens.map((item, idx) =>
        idx === moduloIndex ? { ...item, secoes: [...(item.secoes || []), { ...SECAO_MODULO_INICIAL, imagens: [] }] } : item,
      ),
    }));
  };

  const atualizarSecaoModulo = (moduloIndex, secaoIndex, campo, valor) => {
    setFormulario((atual) => ({
      ...atual,
      itens: atual.itens.map((item, idx) =>
        idx === moduloIndex
          ? {
              ...item,
              secoes: (item.secoes || []).map((secao, idxSecao) =>
                idxSecao === secaoIndex ? { ...secao, [campo]: valor } : secao,
              ),
            }
          : item,
      ),
    }));
  };

  const removerSecaoModulo = (moduloIndex, secaoIndex) => {
    setFormulario((atual) => ({
      ...atual,
      itens: atual.itens.map((item, idx) =>
        idx === moduloIndex ? { ...item, secoes: (item.secoes || []).filter((_, idxSecao) => idxSecao !== secaoIndex) } : item,
      ),
    }));
  };

  // Cada imagem entra como { tipo: 'link', valor } ou { tipo: 'upload', file, nome } —
  // o upload só é enviado ao servidor na publicação (mesmo padrão do vídeo do módulo,
  // que também fica local até a trilha existir).
  const adicionarImagemLinkSecao = (moduloIndex, secaoIndex) => {
    setFormulario((atual) => ({
      ...atual,
      itens: atual.itens.map((item, idx) =>
        idx === moduloIndex
          ? {
              ...item,
              secoes: (item.secoes || []).map((secao, idxSecao) =>
                idxSecao === secaoIndex && (secao.imagens || []).length < MAX_IMAGENS_SECAO
                  ? { ...secao, imagens: [...(secao.imagens || []), { tipo: 'link', valor: '' }] }
                  : secao,
              ),
            }
          : item,
      ),
    }));
  };

  const adicionarImagemUploadSecao = (moduloIndex, secaoIndex, arquivo) => {
    if (!arquivo) return;
    setFormulario((atual) => ({
      ...atual,
      itens: atual.itens.map((item, idx) =>
        idx === moduloIndex
          ? {
              ...item,
              secoes: (item.secoes || []).map((secao, idxSecao) =>
                idxSecao === secaoIndex && (secao.imagens || []).length < MAX_IMAGENS_SECAO
                  ? { ...secao, imagens: [...(secao.imagens || []), { tipo: 'upload', file: arquivo, nome: arquivo.name }] }
                  : secao,
              ),
            }
          : item,
      ),
    }));
  };

  const atualizarImagemSecao = (moduloIndex, secaoIndex, imagemIndex, valor) => {
    setFormulario((atual) => ({
      ...atual,
      itens: atual.itens.map((item, idx) =>
        idx === moduloIndex
          ? {
              ...item,
              secoes: (item.secoes || []).map((secao, idxSecao) =>
                idxSecao === secaoIndex
                  ? {
                      ...secao,
                      imagens: (secao.imagens || []).map((imagem, idxImagem) =>
                        idxImagem === imagemIndex ? { ...imagem, valor } : imagem,
                      ),
                    }
                  : secao,
              ),
            }
          : item,
      ),
    }));
  };

  const removerImagemSecao = (moduloIndex, secaoIndex, imagemIndex) => {
    setFormulario((atual) => ({
      ...atual,
      itens: atual.itens.map((item, idx) =>
        idx === moduloIndex
          ? {
              ...item,
              secoes: (item.secoes || []).map((secao, idxSecao) =>
                idxSecao === secaoIndex
                  ? { ...secao, imagens: (secao.imagens || []).filter((_, idxImagem) => idxImagem !== imagemIndex) }
                  : secao,
              ),
            }
          : item,
      ),
    }));
  };

  const adicionarAnexoModulo = (moduloIndex, arquivo) => {
    if (!arquivo) return;
    setFormulario((atual) => ({
      ...atual,
      itens: atual.itens.map((item, idx) =>
        idx === moduloIndex
          ? { ...item, anexos: [...(item.anexos || []), { id: gerarId(), file: arquivo, permite_download: false }] }
          : item,
      ),
    }));
  };

  const removerAnexoModulo = (moduloIndex, anexoId) => {
    setFormulario((atual) => ({
      ...atual,
      itens: atual.itens.map((item, idx) =>
        idx === moduloIndex ? { ...item, anexos: (item.anexos || []).filter((anexo) => anexo.id !== anexoId) } : item,
      ),
    }));
  };

  const confirmarAceiteTermo = () => {
    if (!modalTermoAberto) return;
    const { moduloIndex, anexoId } = modalTermoAberto;
    setFormulario((atual) => ({
      ...atual,
      itens: atual.itens.map((item, idx) =>
        idx === moduloIndex
          ? {
              ...item,
              anexos: (item.anexos || []).map((anexo) =>
                anexo.id === anexoId ? { ...anexo, permite_download: true } : anexo,
              ),
            }
          : item,
      ),
    }));
    setModalTermoAberto(null);
  };

  const alternarPermiteDownloadAnexoModulo = (moduloIndex, anexo) => {
    if (anexo.permite_download) {
      setFormulario((atual) => ({
        ...atual,
        itens: atual.itens.map((item, idx) =>
          idx === moduloIndex
            ? {
                ...item,
                anexos: (item.anexos || []).map((item2) =>
                  item2.id === anexo.id ? { ...item2, permite_download: false } : item2,
                ),
              }
            : item,
        ),
      }));
      return;
    }
    setModalTermoAberto({ moduloIndex, anexoId: anexo.id });
  };

  // -- Validação por etapa ---------------------------------------------------

  const validarEtapa = (etapa) => {
    if (etapa === 1) {
      if (!formulario.nome.trim()) return 'Informe o nome do treinamento.';
      if (!formulario.id_operacao) return 'Selecione a operação.';
      if (!modoEdicao && !totalParticipantesSelecionados) return 'Inclua ao menos um participante esperado.';
      return '';
    }
    if (etapa === 3) {
      const semTitulo = formulario.itens.some((item) => !item.titulo.trim());
      if (semTitulo) return 'Informe o título de todos os módulos.';
      const semArquivo = formulario.itens.find(
        (item) => item.apenas_documento && !(item.anexos || []).length && !(item.anexos_salvos || []).length,
      );
      if (semArquivo) return `Envie o documento do módulo "${semArquivo.titulo}".`;
      return '';
    }
    if (etapa === 4) return erroDasProvas(formulario.itens);
    return '';
  };

  const avancar = () => {
    const mensagem = validarEtapa(etapaAtual);
    if (mensagem) {
      setErro(mensagem);
      return;
    }
    setErro('');
    setAvisoImportacao('');
    setEtapaAtual((atual) => Math.min(5, atual + 1));
  };

  const voltar = () => {
    setErro('');
    setEtapaAtual((atual) => Math.max(1, atual - 1));
  };

  // -- Publicação -------------------------------------------------------------

  // Imagens do tipo "upload" só viram URL depois que o módulo existe (id_item),
  // então na criação elas entram vazias e, se houver alguma pendente, um
  // segundo PUT finaliza a trilha já com as URLs resolvidas — mesma lógica de
  // "sobe o binário depois de criar" já usada para vídeo/anexo, um nível mais
  // fundo (por seção, não só por módulo).
  const montarPayloadItem = (item, index, idItem) => ({
    ...(idItem ? { id_item: idItem } : {}),
    ...(item.prova ? { prova: item.prova.tem && !provaVazia(item.prova) ? item.prova : { tem: false } } : {}),
    titulo: item.titulo.trim(),
    descricao: (item.descricao || '').trim(),
    ordem: index,
    obrigatorio: !!item.obrigatorio,
    apenas_documento: !!item.apenas_documento,
    tipo_conteudo: item.tipo_conteudo || '',
    conteudo_url: (item.conteudo_url || '').trim(),
    subtitulo: (item.subtitulo || '').trim(),
    texto_principal: (item.texto_principal || '').trim(),
    dica_texto: (item.dica_texto || '').trim(),
    tabela: item.tabela,
    saiba_mais: item.saiba_mais || [],
    secoes: (item.secoes || []).map((secao) => ({
      subtitulo: (secao.subtitulo || '').trim(),
      texto: (secao.texto || '').trim(),
      dica: (secao.dica || '').trim(),
      link: (secao.link || '').trim(),
      imagens: (secao.imagens || [])
        .map((imagem) => (imagem.tipo === 'upload' ? imagem._urlResolvida : imagem.valor))
        .map((url) => (url || '').trim())
        .filter(Boolean),
    })),
  });

  // Envia vídeo/anexos/imagens pendentes de cada módulo (upload que só é
  // possível depois que o módulo já existe, com id_item) e devolve os itens
  // locais com as URLs de imagem resolvidas + se algo foi enviado — usado
  // tanto na criação quanto na edição (mesma lógica, muda só o payload base).
  const mudarModulo = (index, mudar) =>
    setFormulario((atual) => ({ ...atual, itens: atual.itens.map((item, idx) => (idx === index ? mudar(item) : item)) }));

  const fixarIdsDosModulos = (itensServidor) =>
    setFormulario((atual) => ({
      ...atual,
      itens: atual.itens.map((item, idx) => ({ ...item, id_item: itensServidor[idx]?.id_item || item.id_item || null })),
    }));

  // Cada envio concluído sai da fila no próprio formulário: ao repetir, vai só o que faltou.
  const enviarArquivosPendentesDosModulos = async (idTrilha, itensCriados) => {
    const itensAtualizados = formulario.itens.map((item) => ({
      ...item,
      secoes: (item.secoes || []).map((secao) => ({ ...secao, imagens: [...(secao.imagens || [])] })),
    }));
    let houveUploadDeImagem = false;

    for (let index = 0; index < formulario.itens.length; index += 1) {
      const moduloLocal = formulario.itens[index];
      const moduloCriado = itensCriados[index];
      if (!moduloCriado?.id_item) continue;

      if (moduloLocal._videoFile) {
        setProgressoPublicacao(`Enviando vídeo do módulo "${moduloLocal.titulo}"...`);
        await uploadVideoModulo(moduloCriado.id_item, moduloLocal._videoFile);
        mudarModulo(index, (item) => ({ ...item, _videoFile: null, video_nome_original: moduloLocal._videoFile.name }));
      }

      for (const anexo of moduloLocal.anexos || []) {
        setProgressoPublicacao(`Enviando anexo "${anexo.file.name}" (${moduloLocal.titulo})...`);
        let idAnexo = anexo.id_anexo;
        if (!idAnexo) {
          idAnexo = (await uploadAnexoTreinamento(idTrilha, anexo.file, moduloCriado.id_item))?.id_anexo;
          mudarModulo(index, (item) => ({
            ...item,
            anexos: item.anexos.map((outro) => (outro.id === anexo.id ? { ...outro, id_anexo: idAnexo } : outro)),
          }));
        }
        if (anexo.permite_download && idAnexo) {
          await alternarDownloadAnexo(idAnexo, { permite_download: true, termo_aceito: true });
        }
        mudarModulo(index, (item) => ({
          ...item,
          anexos: item.anexos.filter((outro) => outro.id !== anexo.id),
          anexos_salvos: [
            ...(item.anexos_salvos || []),
            { id_anexo: idAnexo, nome_arquivo_original: anexo.file.name, permite_download: anexo.permite_download },
          ],
        }));
      }

      const secoesModulo = moduloLocal.secoes || [];
      for (let s = 0; s < secoesModulo.length; s += 1) {
        const imagensSecao = secoesModulo[s].imagens || [];
        for (let i = 0; i < imagensSecao.length; i += 1) {
          const imagem = imagensSecao[i];
          if (imagem.tipo !== 'upload' || !imagem.file) continue;
          setProgressoPublicacao(`Enviando imagem "${imagem.nome}" (${moduloLocal.titulo})...`);
          const { url } = await uploadImagemSecaoModulo(moduloCriado.id_item, imagem.file);
          const enviada = { tipo: 'link', valor: url };
          itensAtualizados[index].secoes[s].imagens[i] = enviada;
          mudarModulo(index, (item) => ({
            ...item,
            secoes: item.secoes.map((secao, si) =>
              si === s ? { ...secao, imagens: secao.imagens.map((outra, ii) => (ii === i ? enviada : outra)) } : secao,
            ),
          }));
          houveUploadDeImagem = true;
        }
      }
    }

    return { itensAtualizados, houveUploadDeImagem };
  };

  const publicar = async () => {
    const erroProva = erroDasProvas(formulario.itens);
    if (erroProva) {
      setErro(erroProva);
      return;
    }
    setSalvando(true);
    setErro('');
    let idTrilha = idCriado;
    try {
      setProgressoPublicacao(idTrilha ? 'Concluindo o envio...' : 'Criando treinamento...');
      const payload = {
        nome: formulario.nome.trim(),
        descricao: formulario.descricao.trim(),
        ativo: true,
        categoria: formulario.categoria,
        id_operacao: formulario.id_operacao ? Number(formulario.id_operacao) : null,
        modalidade: formulario.modalidade,
        local_padrao: formulario.local_padrao.trim(),
        ministrante_padrao: formulario.ministrante_padrao.trim(),
        ministrante_padrao_email: (formulario.ministrante_padrao_email || '').trim(),
        tipo_obrigatorio: !!formulario.tipo_obrigatorio,
        texto_encerramento: formulario.texto_encerramento.trim(),
        itens: formulario.itens.map((item, index) => montarPayloadItem(item, index, null)),
        ocorrencias: formulario.ocorrencias.map((item) => ({
          data_prevista: item.sem_horario_definido ? null : dataOcorrenciaIso(item.data_prevista),
          sem_horario_definido: !!item.sem_horario_definido || !item.data_prevista,
          local: item.local.trim(),
          ministrante: item.ministrante.trim(),
          ministrante_email: (item.ministrante_email || '').trim(),
          duracao_minutos: Number(item.duracao_minutos) || 60,
        })),
        participantes: formulario.participantes.map((item) => item.id_registro),
        participantes_usuarios: formulario.participantes_usuarios.map((item) => item.id_usuario),
        operacoes: formulario.operacoes_participantes.map((item) => item.chave),
      };

      let itensCriados;
      if (idTrilha) {
        const atualizada = await atualizarTrilhaOnboarding(
          idTrilha,
          montarPayloadBaseEdicao(formulario.itens.map((item, index) => montarPayloadItem(item, index, item.id_item || null))),
        );
        itensCriados = atualizada.itens || [];
      } else {
        const resultado = await criarTreinamentoWizard(payload);
        idTrilha = resultado.trilha.id_trilha;
        itensCriados = resultado.trilha.itens || [];
        setIdCriado(idTrilha);
      }
      fixarIdsDosModulos(itensCriados);

      if (formulario.pptxFile) {
        setProgressoPublicacao('Enviando slide de apresentação...');
        await uploadSlideTreinamento(idTrilha, formulario.pptxFile);
      }

      const { itensAtualizados, houveUploadDeImagem } = await enviarArquivosPendentesDosModulos(idTrilha, itensCriados);

      if (houveUploadDeImagem) {
        setProgressoPublicacao('Salvando imagens dos módulos...');
        await atualizarTrilhaOnboarding(
          idTrilha,
          montarPayloadBaseEdicao(itensAtualizados.map((item, index) => montarPayloadItem(item, index, itensCriados[index]?.id_item))),
        );
      }

      controlador.irParaTelaProtegida('screen-training-trilhas');
    } catch (error) {
      setErro(idTrilha
        ? `Treinamento criado, falta concluir o envio. Publique novamente. ${error?.message || ''}`
        : error?.message || 'Não foi possível publicar o treinamento.');
    } finally {
      setSalvando(false);
      setProgressoPublicacao('');
    }
  };

  // Payload base da edição: nome/categoria/etc. vêm do formulário (editável
  // aqui), mas `ativo`/`conteudo_json` (slides legados)/`saiba_mais_treinamento`
  // não têm campo nesta tela — são devolvidos sem alteração a partir da trilha
  // original para não apagar dado que este wizard não gerencia (mesmo cuidado
  // do bug de perda de dados já corrigido em abrirEdicaoTrilha/normalizarItensParaEnvio).
  const montarPayloadBaseEdicao = (itens) => ({
    nome: formulario.nome.trim(),
    descricao: formulario.descricao.trim(),
    ativo: trilhaOriginal?.ativo !== false,
    categoria: formulario.categoria,
    id_operacao: formulario.id_operacao ? Number(formulario.id_operacao) : null,
    modalidade: formulario.modalidade,
    local_padrao: formulario.local_padrao.trim(),
    ministrante_padrao: formulario.ministrante_padrao.trim(),
    ministrante_padrao_email: (formulario.ministrante_padrao_email || '').trim(),
    tipo_obrigatorio: !!formulario.tipo_obrigatorio,
    texto_encerramento: formulario.texto_encerramento.trim(),
    conteudo_json: trilhaOriginal?.conteudo_json ?? null,
    saiba_mais_treinamento: trilhaOriginal?.saiba_mais_treinamento ?? null,
    itens,
  });

  const salvarEdicao = async () => {
    const erroProva = erroDasProvas(formulario.itens);
    if (erroProva) {
      setErro(erroProva);
      return;
    }
    setSalvando(true);
    setErro('');
    let salvouDados = false;
    try {
      const idTrilha = trilhaOriginal.id_trilha;
      setProgressoPublicacao('Salvando alterações...');
      let resultado = await atualizarTrilhaOnboarding(
        idTrilha,
        montarPayloadBaseEdicao(formulario.itens.map((item, index) => montarPayloadItem(item, index, item.id_item || null))),
      );
      let itensAtuais = resultado.itens || [];
      salvouDados = true;
      fixarIdsDosModulos(itensAtuais);

      if (formulario.pptxFile) {
        setProgressoPublicacao('Enviando novo slide de apresentação...');
        await uploadSlideTreinamento(idTrilha, formulario.pptxFile);
      }

      const { itensAtualizados, houveUploadDeImagem } = await enviarArquivosPendentesDosModulos(idTrilha, itensAtuais);

      if (houveUploadDeImagem) {
        setProgressoPublicacao('Salvando imagens dos módulos...');
        await atualizarTrilhaOnboarding(
          idTrilha,
          montarPayloadBaseEdicao(itensAtualizados.map((item, index) => montarPayloadItem(item, index, itensAtuais[index]?.id_item || item.id_item || null))),
        );
      }

      sessionStorage.removeItem(CHAVE_TRILHA_EDICAO);
      controlador.irParaTelaProtegida('screen-training-trilhas');
    } catch (error) {
      setErro(salvouDados
        ? `Dados salvos, falta concluir o envio. Salve novamente. ${error?.message || ''}`
        : error?.message || 'Não foi possível salvar as alterações do treinamento.');
    } finally {
      setSalvando(false);
      setProgressoPublicacao('');
    }
  };

  const nomeOperacao = useMemo(
    () => operacoes.find((operacao) => String(operacao.id_item) === String(formulario.id_operacao))?.nome || 'Todas',
    [operacoes, formulario.id_operacao],
  );

  // -- Renderização das etapas -------------------------------------------------

  const chip = (chave, texto, aoRemover) => html`
    <span key=${chave} class="tw-chip">
      <span>${texto}</span>
      <button type="button" aria-label="Remover" onClick=${aoRemover}><span class="c-ic">${IconeSvg('close')}</span></button>
    </span>
  `;

  const renderEtapa1 = () => html`
    <div class=${`tw-colunas ${modoEdicao || idCriado ? 'tw-colunas--uma' : ''}`}>
      <div class="tw-esquerda">
        <section class="c-cartao c-cartao-corpo">
          <div class="c-form" style=${{ '--colunas': 4 }}>
            <label class="c-campo tw-2">
              <span class="c-rotulo">Nome do treinamento*</span>
              <input class="c-entrada" value=${formulario.nome} onInput=${(event) => atualizarCampo('nome', event.target.value)} placeholder="Ex.: LGPD para novos colaboradores" />
            </label>
            <label class="c-campo">
              <span class="c-rotulo">Categoria</span>
              <select class="c-entrada" value=${formulario.categoria} onChange=${(event) => atualizarCampo('categoria', event.target.value)}>
                ${(CATEGORIAS_TREINAMENTO.includes(formulario.categoria) ? CATEGORIAS_TREINAMENTO : [...CATEGORIAS_TREINAMENTO, formulario.categoria])
                  .map((categoria) => html`<option key=${categoria} value=${categoria}>${categoria}</option>`)}
              </select>
            </label>
            <label class="c-campo">
              <span class="c-rotulo">Operação*</span>
              <select class="c-entrada" value=${formulario.id_operacao} onChange=${(event) => atualizarCampo('id_operacao', event.target.value)}>
                <option value="">Selecione...</option>
                ${operacoes.map((operacao) => html`<option key=${operacao.id_item} value=${operacao.id_item}>${operacao.nome}</option>`)}
              </select>
            </label>
            <label class="c-campo">
              <span class="c-rotulo">Modalidade</span>
              <select class="c-entrada" value=${formulario.modalidade} onChange=${(event) => atualizarCampo('modalidade', event.target.value)}>
                ${MODALIDADES_TREINAMENTO.map((opcao) => html`<option key=${opcao.value} value=${opcao.value}>${opcao.label}</option>`)}
              </select>
            </label>
            <div class="c-campo">
              <span class="c-rotulo">Ministrante</span>
              <${MinistrantePicker}
                nome=${formulario.ministrante_padrao}
                inputClassName="c-entrada"
                placeholder="Quem aplica"
                onChange=${(nomeSelecionado, emailSelecionado) => {
                  atualizarCampo('ministrante_padrao', nomeSelecionado);
                  atualizarCampo('ministrante_padrao_email', emailSelecionado);
                }}
              />
            </div>
            <div class="c-campo tw-2">
              <span class="c-rotulo">Obrigatório</span>
              <label class="c-marcar tw-alto">
                <input type="checkbox" checked=${formulario.tipo_obrigatorio} onChange=${(event) => atualizarCampo('tipo_obrigatorio', !!event.target.checked)} />
                <span>Treinamento obrigatório</span>
              </label>
            </div>
            <label class="c-campo c-cheio">
              <span class="c-rotulo">Descrição / objetivo</span>
              <textarea class="c-entrada tw-descricao" rows="2" value=${formulario.descricao} onInput=${(event) => atualizarCampo('descricao', event.target.value)}></textarea>
            </label>
          </div>
        </section>

        ${modoEdicao || idCriado ? null : html`
          <section class=${`c-cartao tw-painel ${formulario.ocorrencias.length ? 'tw-cresce' : ''}`}>
            <div class="c-cartao-cab">
              <h2>Datas do treinamento (opcional)</h2>
              <button type="button" class="c-botao c-botao--secundario c-botao--compacto" onClick=${adicionarOcorrencia}><span class="c-ic">${IconeSvg('add')}</span> Adicionar data</button>
            </div>
            ${!formulario.ocorrencias.length ? html`<div class="c-cartao-corpo c-ajuda">Sem data definida. O dia é informado na chamada.</div>` : html`<div class="tw-rola">
              <table class="c-tabela c-tabela--compacta tw-ocorrencias">
                <thead><tr>
                  <th>Data e horário</th><th class="c-centro">Sem horário</th><th>Local</th><th>Responsável</th><th>Duração</th><th class="c-centro">Lembrete</th><th></th>
                </tr></thead>
                <tbody>
                  ${formulario.ocorrencias.map((ocorrencia, index) => html`
                    <tr key=${index}>
                      <td><input class="c-entrada c-entrada--compacta tw-data" type="datetime-local" aria-label="Data e horário" disabled=${ocorrencia.sem_horario_definido} value=${ocorrencia.data_prevista} onInput=${(event) => atualizarOcorrencia(index, 'data_prevista', event.target.value)} /></td>
                      <td class="c-centro"><input type="checkbox" aria-label="Sem horário definido" checked=${ocorrencia.sem_horario_definido} onChange=${(event) => atualizarOcorrencia(index, 'sem_horario_definido', !!event.target.checked)} /></td>
                      <td class="c-estica"><input class="c-entrada c-entrada--compacta" aria-label="Local" value=${ocorrencia.local} onInput=${(event) => atualizarOcorrencia(index, 'local', event.target.value)} /></td>
                      <td class="tw-resp">
                        <${MinistrantePicker}
                          nome=${ocorrencia.ministrante}
                          inputClassName="c-entrada c-entrada--compacta"
                          placeholder="Supervisor/gestor"
                          onChange=${(nomeSelecionado, emailSelecionado) => {
                            atualizarOcorrencia(index, 'ministrante', nomeSelecionado);
                            atualizarOcorrencia(index, 'ministrante_email', emailSelecionado);
                            if (!emailSelecionado) atualizarOcorrencia(index, 'enviar_lembrete_calendario', false);
                          }}
                        />
                      </td>
                      <td><select class="c-entrada c-entrada--compacta tw-duracao" aria-label="Duração" value=${ocorrencia.duracao_minutos} onChange=${(event) => atualizarOcorrencia(index, 'duracao_minutos', Number(event.target.value))}>
                        ${DURACOES_OCORRENCIA.map((opcao) => html`<option key=${opcao.value} value=${opcao.value}>${opcao.label}</option>`)}
                      </select></td>
                      <td class="c-centro"><input type="checkbox" aria-label="Lembrete no calendário do ministrante" title=${ocorrencia.ministrante_email ? 'Lembrete no calendário do ministrante' : 'Escolha um usuário do sistema como responsável'} disabled=${!ocorrencia.ministrante_email} checked=${ocorrencia.enviar_lembrete_calendario} onChange=${(event) => atualizarOcorrencia(index, 'enviar_lembrete_calendario', !!event.target.checked)} /></td>
                      <td class="c-acoes"><button type="button" class="c-botao c-botao--texto c-botao--icone c-botao--compacto" aria-label="Remover data" onClick=${() => removerOcorrencia(index)}><span class="c-ic">${IconeSvg('delete')}</span></button></td>
                    </tr>
                  `)}
                </tbody>
              </table>
            </div>`}
          </section>
        `}
      </div>

      ${modoEdicao || idCriado ? null : html`
        <section class="c-cartao tw-painel">
          <div class="c-cartao-cab">
            <h2>Participantes esperados*</h2>
            <span class="c-selo c-selo--neutro">${totalParticipantesSelecionados}</span>
          </div>
          <div class="tw-participantes">
            <div class="tw-busca">
              <span class="c-com-icone">
                <span class="c-ic">${IconeSvg('search')}</span>
                <input class="c-entrada" aria-label="Buscar participante" placeholder="Buscar por nome ou e-mail" value=${buscaParticipante} onInput=${(event) => setBuscaParticipante(event.target.value)} />
              </span>
              ${buscaParticipante.trim() ? html`
                <div class="tw-resultados">
                  ${buscandoParticipantes ? html`<div class="c-ajuda">Buscando...</div>`
                    : resultadosBusca.usuarios.length || resultadosBusca.candidatos.length
                      ? html`
                        ${resultadosBusca.usuarios.map((usuario) => html`
                          <button key=${`u-${usuario.id_usuario}`} type="button" class="c-botao c-botao--texto" onClick=${() => adicionarUsuarioParticipante(usuario)}>
                            ${usuario.nome} · ${usuario.perfil_nome || usuario.perfil || 'Usuário'}
                          </button>`)}
                        ${resultadosBusca.candidatos.map((candidato) => html`
                          <button key=${`c-${candidato.id_registro}`} type="button" class="c-botao c-botao--texto" onClick=${() => adicionarParticipante(candidato)}>
                            ${candidato.nome_candidato} · ${candidato.vaga || 'Candidato'}
                          </button>`)}
                      `
                      : html`<div class="c-ajuda">Nenhum resultado.</div>`}
                </div>` : null}
            </div>
            <div class="tw-linha">
              <select class="c-entrada" aria-label="Operação inteira" value=${operacaoParaAdicionar} onChange=${(event) => setOperacaoParaAdicionar(event.target.value)}>
                <option value="">Operação inteira...</option>
                ${operacoesTreinamento.map((operacao) => html`<option key=${operacao.chave} value=${operacao.chave}>${operacao.nome} (${Number(operacao.total_usuarios || 0)})</option>`)}
              </select>
              <button type="button" class="c-botao c-botao--secundario" disabled=${!operacaoParaAdicionar} onClick=${adicionarOperacaoParticipante}>Adicionar</button>
            </div>
            <div class="tw-chips">
              ${formulario.operacoes_participantes.map((operacao) => chip(`o-${operacao.chave}`, `Operação ${operacao.nome} (${Number(operacao.total_usuarios || 0)})`, () => removerOperacaoParticipante(operacao.chave)))}
              ${formulario.participantes_usuarios.map((usuario) => chip(`u-${usuario.id_usuario}`, `${usuario.nome} · ${usuario.perfil_nome || 'Usuário'}`, () => removerUsuarioParticipante(usuario.id_usuario)))}
              ${formulario.participantes.map((candidato) => chip(`c-${candidato.id_registro}`, `${candidato.nome_candidato} · Candidato`, () => removerParticipante(candidato.id_registro)))}
              ${!totalParticipantesSelecionados ? html`<span class="c-ajuda">Nenhum participante.</span>` : null}
            </div>
          </div>
        </section>
      `}
    </div>
  `;

  const adicionarEAbrirModulo = () => {
    adicionarModulo();
    setModuloSelecionado(formulario.itens.length);
    setAbaModulo('conteudo');
  };

  const moverEAcompanhar = (index, direcao) => {
    const destino = index + direcao;
    if (destino < 0 || destino >= formulario.itens.length) return;
    moverModulo(index, direcao);
    setModuloSelecionado((atual) => (atual === index ? destino : atual === destino ? index : atual));
  };

  const excluirModulo = (index) => {
    removerModulo(index);
    setModuloSelecionado((atual) => Math.max(0, atual > index || atual === formulario.itens.length - 1 ? atual - 1 : atual));
  };

  const renderDocumentos = (modulo, index) => html`
    <label class="c-botao c-botao--secundario tw-upload">
      <span class="c-ic">${IconeSvg('upload_file')}</span> Enviar documento
      <input type="file" class="c-oculto" accept=".pdf,.doc,.docx,.png,.jpg,.jpeg" onChange=${(event) => { adicionarAnexoModulo(index, event.target.files?.[0]); event.target.value = ''; }} />
    </label>
    ${(modulo.anexos || []).length || (modulo.anexos_salvos || []).length ? html`
      <div class="c-tabela-caixa">
        <table class="c-tabela c-tabela--compacta">
          <thead><tr><th class="c-estica">Documento</th><th>Download</th><th></th></tr></thead>
          <tbody>
            ${(modulo.anexos_salvos || []).map((anexo) => html`
              <tr key=${`salvo-${anexo.id_anexo}`}>
                <td>${anexo.nome_arquivo_original}</td>
                <td class="c-secundario">${anexo.permite_download ? 'Liberado' : 'Não liberado'}</td>
                <td></td>
              </tr>`)}
            ${(modulo.anexos || []).map((anexo) => html`
              <tr key=${anexo.id}>
                <td>${anexo.file.name}</td>
                <td><label class="c-marcar"><input type="checkbox" checked=${anexo.permite_download} onChange=${() => alternarPermiteDownloadAnexoModulo(index, anexo)} /> Permitir ao aluno</label></td>
                <td class="c-acoes"><button type="button" class="c-botao c-botao--texto c-botao--icone c-botao--compacto" aria-label="Remover documento" onClick=${() => removerAnexoModulo(index, anexo.id)}><span class="c-ic">${IconeSvg('delete')}</span></button></td>
              </tr>`)}
          </tbody>
        </table>
      </div>` : html`<span class="c-ajuda">Nenhum documento.</span>`}
  `;

  const renderModuloForm = (modulo, index) => {
    const soDocumento = !!modulo.apenas_documento;
    const abas = [
      ['conteudo', 'Conteúdo'],
      ['midia', 'Mídia'],
      ['secoes', 'Seções', (modulo.secoes || []).length],
      ['saiba', 'Saiba +', (modulo.saiba_mais || []).length],
      ['documentos', 'Documentos', (modulo.anexos || []).length + (modulo.anexos_salvos || []).length],
    ];
    return html`
    <section key=${index} class="c-cartao tw-painel">
      <div class="tw-cabecalho-modulo">
        <label class="c-campo tw-cresce">
          <span class="c-rotulo">Nome do módulo*</span>
          <input class="c-entrada" value=${modulo.titulo} onInput=${(event) => atualizarModulo(index, 'titulo', event.target.value)} />
        </label>
        <label class="c-marcar tw-alto">
          <input type="checkbox" checked=${soDocumento} onChange=${(event) => atualizarModulo(index, 'apenas_documento', !!event.target.checked)} />
          <span>Apenas documento complementar</span>
        </label>
        <label class="c-marcar tw-alto">
          <input type="checkbox" disabled=${soDocumento} checked=${modulo.obrigatorio} onChange=${(event) => atualizarModulo(index, 'obrigatorio', !!event.target.checked)} />
          <span>Módulo obrigatório</span>
        </label>
      </div>
      <div class="c-abas" role="tablist" aria-label="Partes do módulo">
        ${abas.map(([chave, rotulo, conta]) => html`
          <button key=${chave} type="button" role="tab" class="c-aba" disabled=${soDocumento} aria-selected=${String(!soDocumento && abaModulo === chave)} onClick=${() => setAbaModulo(chave)}>
            ${rotulo}${conta ? html`<span class="c-conta">${conta}</span>` : null}
          </button>`)}
      </div>
      <div class="tw-rola tw-corpo-modulo">
        ${soDocumento ? html`
          <label class="c-campo">
            <span class="c-rotulo">Subtítulo</span>
            <input class="c-entrada" disabled value=${modulo.subtitulo} />
          </label>
          <span class="c-ajuda">Conteúdo definido pelo documento.</span>
          ${renderDocumentos(modulo, index)}
        ` : abaModulo === 'conteudo' ? html`
          <label class="c-campo">
            <span class="c-rotulo">Subtítulo</span>
            <input class="c-entrada" value=${modulo.subtitulo} onInput=${(event) => atualizarModulo(index, 'subtitulo', event.target.value)} />
          </label>
          <div class="c-campo tw-editor">
            <span class="c-rotulo">Texto principal</span>
            <${EditorRicoModulo} valor=${modulo.texto_principal} onChange=${(valor) => atualizarModulo(index, 'texto_principal', valor)} placeholder="Conteúdo principal deste módulo..." />
          </div>
          <label class="c-campo">
            <span class="c-rotulo">Dica</span>
            <input class="c-entrada" value=${modulo.dica_texto} onInput=${(event) => atualizarModulo(index, 'dica_texto', event.target.value)} />
          </label>
        ` : abaModulo === 'midia' ? html`
          <div class="c-form" style=${{ '--colunas': 3 }}>
            <label class="c-campo">
              <span class="c-rotulo">Tipo de conteúdo</span>
              <select class="c-entrada" value=${modulo.tipo_conteudo} onChange=${(event) => atualizarModulo(index, 'tipo_conteudo', event.target.value)}>
                ${TIPOS_CONTEUDO.map((opcao) => html`<option key=${opcao.value} value=${opcao.value}>${opcao.label}</option>`)}
              </select>
            </label>
            <label class="c-campo tw-2">
              <span class="c-rotulo">Link/embed</span>
              <input class="c-entrada" value=${modulo.conteudo_url} disabled=${!modulo.tipo_conteudo} onInput=${(event) => atualizarModulo(index, 'conteudo_url', event.target.value)} />
            </label>
            <label class="c-campo c-cheio">
              <span class="c-rotulo">Ou anexar vídeo</span>
              <input type="file" accept=".mp4,.webm" onChange=${(event) => atualizarModulo(index, '_videoFile', event.target.files?.[0] || null)} />
              ${modulo._videoFile ? html`<span class="c-ajuda">${modulo._videoFile.name}</span>` : modulo.video_nome_original ? html`<span class="c-ajuda">Atual: ${modulo.video_nome_original}</span>` : null}
            </label>
          </div>
        ` : abaModulo === 'secoes' ? html`
      <div class="mb-3">
        ${(modulo.secoes || []).map(
          (secao, secaoIndex) => html`
            <div key=${secaoIndex} class="rh-section-card rh-section-card--flat mb-2" style=${{ padding: '16px' }}>
              <div class="d-flex align-items-center gap-2 mb-2">
                <input
                  class="form-control form-control-sm flex-grow-1"
                  placeholder="Subtítulo desta seção"
                  value=${secao.subtitulo}
                  onInput=${(event) => atualizarSecaoModulo(index, secaoIndex, 'subtitulo', event.target.value)}
                />
                <button type="button" class="btn btn-outline-danger btn-sm flex-shrink-0" onClick=${() => removerSecaoModulo(index, secaoIndex)}>
                  <span class="material-symbols-outlined">${IconeSvg('delete')}</span>
                  Remover
                </button>
              </div>
              <div class="mb-2">
                <${EditorRicoModulo}
                  valor=${secao.texto}
                  onChange=${(valor) => atualizarSecaoModulo(index, secaoIndex, 'texto', valor)}
                  placeholder="Texto desta seção..."
                />
              </div>
              <div class="row g-2 mb-2">
                <div class="col-md-6">
                  <label class="process-create-field mb-0">
                    <span>Dica (opcional)</span>
                    <input
                      class="form-control form-control-sm"
                      placeholder="Uma dica rápida sobre esta seção"
                      value=${secao.dica}
                      onInput=${(event) => atualizarSecaoModulo(index, secaoIndex, 'dica', event.target.value)}
                    />
                  </label>
                </div>
                <div class="col-md-6">
                  <label class="process-create-field mb-0">
                    <span>Link (opcional)</span>
                    <input
                      class="form-control form-control-sm"
                      placeholder="https://..."
                      value=${secao.link}
                      onInput=${(event) => atualizarSecaoModulo(index, secaoIndex, 'link', event.target.value)}
                    />
                  </label>
                </div>
              </div>
              <span class="d-block mb-2 small text-muted">
                Imagens desta seção (opcional — link ou upload, máx. ${MAX_IMAGENS_SECAO})
              </span>
              ${(secao.imagens || []).map(
                (imagem, imagemIndex) => html`
                  <div key=${imagemIndex} class="d-flex gap-2 mb-1 align-items-center">
                    ${imagem.tipo === 'upload'
                      ? html`
                          <span class="form-control form-control-sm d-flex align-items-center gap-1 text-truncate">
                            <span class="material-symbols-outlined" style=${{ fontSize: '16px' }}>${IconeSvg('image')}</span>
                            ${imagem.nome}
                          </span>
                        `
                      : html`
                          <input
                            class="form-control form-control-sm"
                            placeholder="Ex.: https://exemplo.sharepoint.com/imagem.png"
                            value=${imagem.valor}
                            onInput=${(event) => atualizarImagemSecao(index, secaoIndex, imagemIndex, event.target.value)}
                          />
                        `}
                    <button
                      type="button"
                      class="btn btn-outline-danger btn-sm"
                      onClick=${() => removerImagemSecao(index, secaoIndex, imagemIndex)}
                    >
                      <span class="material-symbols-outlined">${IconeSvg('close')}</span>
                    </button>
                  </div>
                `,
              )}
              ${(secao.imagens || []).length >= MAX_IMAGENS_SECAO
                ? html`<span class="small text-muted">Limite de ${MAX_IMAGENS_SECAO} imagens por seção atingido.</span>`
                : html`
                    <div class="d-flex flex-wrap gap-2">
                      <button
                        type="button"
                        class="btn btn-outline-secondary btn-sm"
                        onClick=${() => adicionarImagemLinkSecao(index, secaoIndex)}
                      >
                        <span class="material-symbols-outlined">${IconeSvg('add')}</span>
                        Adicionar link de imagem
                      </button>
                      <label class="btn btn-outline-secondary btn-sm mb-0">
                        <span class="material-symbols-outlined">${IconeSvg('upload_file')}</span>
                        Enviar imagem do computador
                        <input
                          type="file"
                          accept=".png,.jpg,.jpeg"
                          style=${{ display: 'none' }}
                          onChange=${(event) => {
                            adicionarImagemUploadSecao(index, secaoIndex, event.target.files?.[0]);
                            event.target.value = '';
                          }}
                        />
                      </label>
                    </div>
                  `}
            </div>
          `,
        )}
        <button type="button" class="btn btn-outline-primary btn-sm" onClick=${() => adicionarSecaoModulo(index)}>
          <span class="material-symbols-outlined">${IconeSvg('add')}</span>
          Adicionar texto
        </button>
      </div>
        ` : abaModulo === 'saiba' ? html`
      <div class="mb-3">
                ${(modulo.saiba_mais || []).map(
          (entrada, entradaIndex) => html`
            <div key=${entradaIndex} class="row g-2 mb-1 align-items-center">
              <div class="col-md-2">
                <select
                  class="form-select form-select-sm"
                  value=${entrada.tipo}
                  onChange=${(event) => atualizarSaibaMaisModulo(index, entradaIndex, 'tipo', event.target.value)}
                >
                  <option value="dica">Dica</option>
                  <option value="link">Link</option>
                </select>
              </div>
              <div class=${entrada.tipo === 'link' ? 'col-md-4' : 'col-md-9'}>
                <input
                  class="form-control form-control-sm"
                  placeholder=${entrada.tipo === 'link' ? 'Título do link' : 'Texto da dica'}
                  value=${entrada.texto}
                  onInput=${(event) => atualizarSaibaMaisModulo(index, entradaIndex, 'texto', event.target.value)}
                />
              </div>
              ${entrada.tipo === 'link'
                ? html`
                    <div class="col-md-5">
                      <input
                        class="form-control form-control-sm"
                        placeholder="URL"
                        value=${entrada.url}
                        onInput=${(event) => atualizarSaibaMaisModulo(index, entradaIndex, 'url', event.target.value)}
                      />
                    </div>
                  `
                : null}
              <div class="col-md-1">
                <button type="button" class="btn btn-outline-danger btn-sm" onClick=${() => removerSaibaMaisModulo(index, entradaIndex)}>
                  <span class="material-symbols-outlined">${IconeSvg('close')}</span>
                </button>
              </div>
            </div>
          `,
        )}
        <button type="button" class="btn btn-outline-primary btn-sm" onClick=${() => adicionarSaibaMaisModulo(index)}>
          <span class="material-symbols-outlined">${IconeSvg('add')}</span>
          Adicionar item Saiba +
        </button>
      </div>
        ` : renderDocumentos(modulo, index)}
      </div>
    </section>
  `;
  };

  const renderEtapa2 = () => html`
    <section class="process-create-card">
      <div class="process-create-section-title">
        <span class="material-symbols-outlined">${IconeSvg('upload_file')}</span>
        <h2>Como montar o treinamento?</h2>
      </div>
      <p class="text-muted small">
        Escolha entre importar o treinamento completo (todos os módulos de uma vez) via um arquivo JSON, ou montar os
        módulos manualmente na próxima etapa.
      </p>
      <div class="process-create-choice-grid">
        <div class="process-create-choice-card">
          <span class="material-symbols-outlined">${IconeSvg('upload_file')}</span>
          <h3>Adicionar treinamento completo via JSON</h3>
          <p class="text-muted small">
            Suba um arquivo com todos os módulos do treinamento de uma vez só. Baixe o molde para ver o formato esperado.
          </p>
          <div class="d-flex flex-wrap gap-2">
            <label class="btn btn-primary btn-sm mb-0">
              <span class="material-symbols-outlined">${IconeSvg('upload_file')}</span>
              ${importandoTreinamento ? 'Importando...' : 'Importar JSON'}
              <input
                type="file"
                accept="application/json"
                style=${{ display: 'none' }}
                disabled=${importandoTreinamento}
                onChange=${handleUploadJsonTreinamentoCompleto}
              />
            </label>
            <button type="button" class="btn btn-outline-secondary btn-sm" onClick=${handleBaixarModeloTreinamentoCompleto}>
              <span class="material-symbols-outlined">${IconeSvg('download')}</span>
              Baixar molde
            </button>
          </div>
        </div>
        <div class="process-create-choice-card">
          <span class="material-symbols-outlined">${IconeSvg('edit_note')}</span>
          <h3>Criar manualmente</h3>
          <p class="text-muted small">Monte os módulos um a um, com todos os campos disponíveis para preencher na tela.</p>
          <button type="button" class="btn btn-primary btn-sm" onClick=${() => setEtapaAtual(3)}>
            <span class="material-symbols-outlined">${IconeSvg('arrow_forward')}</span>
            Criar módulos manualmente
          </button>
        </div>
      </div>
    </section>
  `;

  const renderEtapa3 = () => {
    const ativo = Math.min(moduloSelecionado, formulario.itens.length - 1);
    return html`
    <div class="tw-modulos">
      <aside class="c-cartao tw-painel">
        <div class="tw-lista-acoes">
          <button type="button" class="c-botao c-botao--secundario c-botao--compacto" onClick=${adicionarEAbrirModulo}><span class="c-ic">${IconeSvg('add')}</span> Adicionar</button>
          <label class="c-botao c-botao--secundario c-botao--compacto">
            <span class="c-ic">${IconeSvg('upload_file')}</span> Importar
            <input type="file" accept="application/json" class="c-oculto" onChange=${handleUploadJsonModulo} />
          </label>
          <button type="button" class="c-botao c-botao--texto c-botao--icone c-botao--compacto" title="Baixar modelo JSON" aria-label="Baixar modelo JSON" onClick=${handleBaixarModeloJson}><span class="c-ic">${IconeSvg('download')}</span></button>
        </div>
        <ol class="tw-lista">
          ${formulario.itens.map((modulo, index) => html`
            <li key=${index} class=${index === ativo ? 'is-ativo' : ''}>
              <button type="button" class="tw-item" title=${modulo.titulo} aria-current=${index === ativo ? 'true' : null} onClick=${() => setModuloSelecionado(index)}>
                ${index + 1}. ${modulo.titulo || 'Sem nome'}
              </button>
              <button type="button" class="c-botao c-botao--texto c-botao--icone c-botao--compacto" aria-label="Mover para cima" disabled=${index === 0} onClick=${() => moverEAcompanhar(index, -1)}><span class="c-ic">${IconeSvg('arrow_upward')}</span></button>
              <button type="button" class="c-botao c-botao--texto c-botao--icone c-botao--compacto" aria-label="Mover para baixo" disabled=${index === formulario.itens.length - 1} onClick=${() => moverEAcompanhar(index, 1)}><span class="c-ic">${IconeSvg('arrow_downward')}</span></button>
              <button type="button" class="c-botao c-botao--texto c-botao--icone c-botao--compacto" aria-label="Excluir módulo" onClick=${() => excluirModulo(index)}><span class="c-ic">${IconeSvg('delete')}</span></button>
            </li>`)}
        </ol>
      </aside>
      ${formulario.itens.length ? renderModuloForm(formulario.itens[ativo], ativo) : html`<section class="c-cartao c-cartao-corpo"><span class="c-ajuda">Nenhum módulo. Use Adicionar ou Importar.</span></section>`}
    </div>
  `;
  };

  const renderProva = (modulo, index) => {
    const prova = modulo.prova || PROVA_INICIAL;
    const { questoes } = prova;
    const salvar = (dados) => atualizarModulo(index, 'prova', { ...prova, ...dados });
    const salvarQuestao = (q, dados) => salvar({ questoes: questoes.map((item, i) => (i === q ? { ...item, ...dados } : item)) });
    const limitar = (valor, max) => (valor === '' ? '' : Math.min(max, Math.max(0, Number(valor))));
    const total = questoes.reduce((soma, q) => soma + Number(q.pontos || 0), 0);
    const numero = (rotulo, campo, max) => html`
      <label class="tw-inline">${rotulo}
        <input class=${`c-entrada tw-grande tw-grande--${campo}`} type="number" min="0" max=${max} disabled=${!prova.tem} value=${prova[campo]} onInput=${(event) => salvar({ [campo]: limitar(event.target.value, max) })} />
      </label>`;

    const cartao = (questao, q) => html`
      <div key=${q} class="tw-questao">
        <div class="tw-questao-topo">
          <label class="c-campo tw-cresce">
            <span class="c-rotulo">Questão ${q + 1}</span>
            <textarea class="c-entrada tw-enunciado" rows="2" value=${questao.enunciado} onInput=${(event) => salvarQuestao(q, { enunciado: event.target.value })}></textarea>
          </label>
          <label class="c-campo tw-numero">
            <span class="c-rotulo">Pontos</span>
            <input class="c-entrada" type="number" min="0" max="10" value=${questao.pontos} onInput=${(event) => salvarQuestao(q, { pontos: limitar(event.target.value, 10) })} />
          </label>
          <button type="button" class="c-botao c-botao--texto c-botao--icone" title="Excluir questão" aria-label="Excluir questão" onClick=${() => salvar({ questoes: questoes.filter((_, i) => i !== q) })}><span class="c-ic">${IconeSvg('delete')}</span></button>
        </div>
        
        ${questao.alternativas.map((alternativa, a) => html`
          <div key=${a} class="tw-alternativa">
            <input type="radio" name=${`correta-${index}-${q}`} aria-label=${`Alternativa ${a + 1} é a correta`} checked=${questao.correta === a} onChange=${() => salvarQuestao(q, { correta: a })} />
            <input class="c-entrada c-entrada--compacta" aria-label=${`Alternativa ${a + 1}`} placeholder=${`Alternativa ${a + 1}`} value=${alternativa} onInput=${(event) => salvarQuestao(q, { alternativas: questao.alternativas.map((t, i) => (i === a ? event.target.value : t)) })} />
            <button type="button" class="c-botao c-botao--texto c-botao--icone c-botao--compacto" aria-label=${`Excluir alternativa ${a + 1}`} disabled=${questao.alternativas.length <= 2} onClick=${() => salvarQuestao(q, { alternativas: questao.alternativas.filter((_, i) => i !== a), correta: questao.correta === a ? 0 : questao.correta - (a < questao.correta ? 1 : 0) })}><span class="c-ic">${IconeSvg('delete')}</span></button>
          </div>`)}
        <div class="tw-linha tw-alt-rodape"><button type="button" class="c-botao c-botao--texto c-botao--compacto" onClick=${() => salvarQuestao(q, { alternativas: [...questao.alternativas, ''] })}><span class="c-ic">${IconeSvg('add')}</span> Adicionar alternativa</button><span class="c-ajuda">Marque a correta</span></div>
      </div>`;

    return html`
    <section class=${`c-cartao tw-painel tw-prova ${corTreinamento(idTrilhaEdicao)}`}>
      <div class="tw-barra"></div>
      <div class="tw-janela-topo">
        <span class="tw-selo">Módulo ${index + 1}</span>
        <h2>${modulo.titulo || 'Sem nome'}</h2>
        <label class="c-marcar">
          <input type="checkbox" checked=${prova.tem} onChange=${(event) => salvar({ tem: !!event.target.checked })} />
          <span>Este módulo tem prova</span>
        </label>
      </div>
      <div class="tw-prova-numeros">
        ${numero('Nota mínima', 'nota_minima', 10)}
        ${numero('Tempo (min)', 'tempo_minutos', 600)}
        <strong>Total ${total} ${total === 1 ? 'ponto' : 'pontos'}</strong>
        <span class="c-ajuda">Nota = pontos obtidos ÷ total × 10</span>
      </div>
      <div class="tw-rola tw-corpo-prova">
        ${!prova.tem ? html`<span class="c-ajuda">Módulo sem prova.</span>` : html`
          <div class="tw-questoes">${questoes.map(cartao)}</div>
          <button type="button" class="c-botao c-botao--secundario c-botao--compacto tw-upload" onClick=${() => salvar({ questoes: [...questoes, QUESTAO_INICIAL] })}><span class="c-ic">${IconeSvg('add')}</span> Adicionar questão</button>`}
      </div>
    </section>`;
  };

  const renderEtapa5 = () => {
    const ativo = Math.min(moduloSelecionado, formulario.itens.length - 1);
    return html`
    <div class="tw-final">
      <div class="c-abas" role="tablist" aria-label="Encerramento">
        ${[['provas', 'Provas'], ['mensagem', 'Mensagem final']].map(([chave, rotulo]) => html`
          <button key=${chave} type="button" role="tab" class="c-aba" aria-selected=${String(abaFinal === chave)} onClick=${() => setAbaFinal(chave)}>${rotulo}</button>`)}
      </div>
      ${abaFinal === 'mensagem' ? html`
        <label class="c-campo tw-mensagem">
          <span class="c-rotulo">Texto de encerramento</span>
          <textarea class="c-entrada" value=${formulario.texto_encerramento} onInput=${(event) => atualizarCampo('texto_encerramento', event.target.value)}></textarea>
        </label>` : html`
        <div class=${`tw-faixa ${corTreinamento(idTrilhaEdicao)}`} role="group" aria-label="Módulos">
          ${formulario.itens.map((modulo, index) => {
            const prova = modulo.prova || PROVA_INICIAL;
            return html`
            <button key=${index} type="button" class="tw-modulo" title=${modulo.titulo} aria-pressed=${String(index === ativo)} onClick=${() => setModuloSelecionado(index)}>
              <span class="tw-numero-modulo">${index + 1}</span>
              <span>${modulo.titulo || 'Sem nome'}</span>
              <span class="c-conta" title="Questões">${prova.tem ? prova.questoes.length : 0}</span>
            </button>`;
          })}
        </div>
        ${formulario.itens.length ? renderProva(formulario.itens[ativo], ativo) : html`<section class="c-cartao c-cartao-corpo"><span class="c-ajuda">Nenhum módulo criado.</span></section>`}`}
    </div>
  `;
  };

  const renderEtapa6 = () => html`
    <section class="process-create-card">
      <div class="process-create-section-title">
        <span class="material-symbols-outlined">${IconeSvg('publish')}</span>
        <h2>Revisão e Publicação</h2>
      </div>
      <div class="process-final-review">
        ${[
          ['Nome', formulario.nome || '-'],
          ['Categoria', formulario.categoria],
          ['Operação', nomeOperacao],
          ['Modalidade', MODALIDADES_TREINAMENTO.find((m) => m.value === formulario.modalidade)?.label || '-'],
          ['Obrigatório', formulario.tipo_obrigatorio ? 'Sim' : 'Não'],
          ...(modoEdicao
            ? []
            : [
                ['Datas', String(formulario.ocorrencias.length)],
                ['Participantes', resumoParticipantes()],
              ]),
          ['Módulos', String(formulario.itens.length)],
          [
            'Documentos anexos (por módulo)',
            String(formulario.itens.reduce((total, item) => total + (item.anexos?.length || 0), 0)),
          ],
          [
            'Imagens (por módulo)',
            String(
              formulario.itens.reduce(
                (total, item) => total + (item.secoes || []).reduce((sub, secao) => sub + (secao.imagens?.length || 0), 0),
                0,
              ),
            ),
          ],
        ].map(
          ([label, value]) => html`
            <span key=${label}>
              <strong>${label}</strong>
              ${value}
            </span>
          `,
        )}
      </div>
    </section>
  `;

  const conteudoPorEtapa = {
    1: renderEtapa1,
    2: renderEtapa2,
    3: renderEtapa3,
    4: renderEtapa5,
    5: renderEtapa6,
  };

  if (carregandoEdicao) {
    return html`
      <${PainelRh} screenId="screen-training-create" navAtiva="screen-training-create" controlador=${controlador}>
        <${LoadingState} titulo="Carregando treinamento" />
      <//>
    `;
  }

  const cancelarEVoltar = () => {
    if (modoEdicao) sessionStorage.removeItem(CHAVE_TRILHA_EDICAO);
    controlador.irParaTelaProtegida('screen-training-trilhas');
  };

  return html`
    <${PainelRh}
      screenId="screen-training-create"
      navAtiva="screen-training-create"
      subtituloMarca=${modoEdicao ? 'Editar treinamento' : 'Criar treinamento'}
      placeholderBusca=${modoEdicao ? 'Editar treinamento' : 'Novo treinamento'}
      controlador=${controlador}
      buscaGlobal=${false}
    >
      <div class=${`tw-moldura ${etapaAtual === 4 && abaFinal === 'provas' ? 'tw-moldura--justa' : ''}`}>
        <header class="tw-topo">
          <h1>${modoEdicao ? 'Editar treinamento' : 'Novo treinamento'}</h1>
          <ol class="c-etapas" aria-label="Etapas">
            ${ETAPAS.map(([numero, rotulo], indice) => html`
              <li key=${numero} class=${`c-etapa ${indice + 1 < etapaAtual ? 'c-feita' : ''}`} aria-current=${indice + 1 === etapaAtual ? 'step' : null}>${rotulo}</li>`)}
          </ol>
        </header>

        <div class="tw-area">${conteudoPorEtapa[etapaAtual]()}</div>

        <footer class="tw-rodape">
          <button type="button" class="c-botao c-botao--texto" disabled=${salvando} onClick=${cancelarEVoltar}>Cancelar</button>
          <span class=${erro ? 'c-erro' : 'c-ajuda'} role=${erro ? 'alert' : 'status'}>${erro || avisoImportacao || progressoPublicacao}</span>
          ${etapaAtual > 1 ? html`<button type="button" class="c-botao c-botao--secundario" disabled=${salvando} onClick=${voltar}><span class="c-ic">${IconeSvg('arrow_back')}</span> Voltar</button>` : null}
          ${etapaAtual < 5
            ? html`<button type="button" class="c-botao c-botao--principal" disabled=${salvando} onClick=${avancar}>Próximo <span class="c-ic">${IconeSvg('arrow_forward')}</span></button>`
            : html`<button type="button" class="c-botao c-botao--principal" disabled=${salvando} onClick=${modoEdicao ? salvarEdicao : publicar}><span class="c-ic">${IconeSvg('check')}</span> ${modoEdicao ? (salvando ? 'Salvando...' : 'Salvar alterações') : (salvando ? 'Publicando...' : 'Publicar treinamento')}</button>`}
        </footer>
      </div>

      ${modalTermoAberto
        ? html`
            <div class="modal-backdrop show" style=${{ zIndex: 1050 }}></div>
            <div class="modal d-block" tabindex="-1" style=${{ zIndex: 1060 }}>
              <div class="modal-dialog">
                <div class="modal-content">
                  <div class="modal-header">
                    <h5 class="modal-title">Liberar download do documento</h5>
                  </div>
                  <div class="modal-body">
                    <p>${TERMO_LGPD_ANEXO}</p>
                    <label class="d-flex align-items-start gap-2">
                      <input type="checkbox" onChange=${(event) => setModalTermoAberto({ ...modalTermoAberto, _aceito: event.target.checked })} />
                      <span>Li e aceito o termo de responsabilidade acima.</span>
                    </label>
                  </div>
                  <div class="modal-footer">
                    <button type="button" class="btn btn-outline-secondary" onClick=${() => setModalTermoAberto(null)}>Cancelar</button>
                    <button type="button" class="btn btn-primary" disabled=${!modalTermoAberto._aceito} onClick=${confirmarAceiteTermo}>Confirmar liberação</button>
                  </div>
                </div>
              </div>
            </div>
          `
        : null}
    </${PainelRh}>
  `;
}

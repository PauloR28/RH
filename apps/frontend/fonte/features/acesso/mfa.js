// Verificação em duas etapas (MFA) — amostra aprovada: login com código, primeiro acesso, códigos de recuperação,
// Configurações › Ambiente › Segurança e a seção do TI em Editar usuário.
import { html, useEffect, useState } from '../../infraestrutura-react.js?v=20261208-treinamento-provas';
import { Ic, Janela, Selo } from '../../ui/components/ds.js?v=20261208-treinamento-provas';
import {
  ativarMfaApi, definirExigenciaMfaUsuario, gerarCodigosMfaApi, iniciarMfaApi, lerMeuMfa, lerMfaUsuario,
} from '../../services/api/mfa.js?v=20261208-treinamento-provas';
import { redefinirMfaUsuario } from '../../services/api/settings.js?v=20261208-treinamento-provas';

export const semPrefixoMfa = (texto) => String(texto || '').replace(/^MFA_[A-Z_]+:\s*/, '');

const MOTIVO_MINIMO = 5;

function Erro({ texto }) {
  if (!texto) return null;
  return html`<div class="c-faixa c-faixa--perigo" role="alert"><${Ic} nome="warning-octagon" /><div class="c-faixa-txt"><p>${semPrefixoMfa(texto)}</p></div></div>`;
}

function CampoCodigo({ id, valor, aoMudar, aoEnter, recuperacao = false, rotulo = '' }) {
  const texto = rotulo || (recuperacao ? 'Código de recuperação' : 'Código de 6 números');
  return html`<div class="c-login-campo">
    <label for=${id}>${texto}</label>
    <input
      id=${id}
      class="c-entrada c-mfa-codigo"
      inputmode=${recuperacao ? 'text' : 'numeric'}
      autocomplete="one-time-code"
      maxlength=${recuperacao ? 11 : 6}
      placeholder=${recuperacao ? 'XXXXX-XXXXX' : '000000'}
      value=${valor}
      onInput=${(e) => aoMudar(recuperacao ? e.target.value.toUpperCase() : e.target.value.replace(/\D/g, ''))}
      onKeyDown=${(e) => { if (e.key === 'Enter') { e.preventDefault(); aoEnter?.(); } }}
    />
  </div>`;
}

function useCopiar() {
  const [copiado, setCopiado] = useState(false);
  const copiar = async (texto) => {
    try {
      await navigator.clipboard.writeText(texto);
      setCopiado(true);
      window.setTimeout(() => setCopiado(false), 2000);
    } catch {
      setCopiado(false);
    }
  };
  return [copiado, copiar];
}

// 1) Login: a conta tem MFA ativo. Fica dentro do <form> do login, por isso não abre outro formulário.
export function PassoCodigoLogin({ aoConfirmar, aoVoltar }) {
  const [codigo, setCodigo] = useState('');
  const [recuperacao, setRecuperacao] = useState(false);
  const [erro, setErro] = useState('');
  const [enviando, setEnviando] = useState(false);
  const completo = recuperacao ? codigo.replace(/[^A-Z0-9]/g, '').length === 10 : codigo.length === 6;

  const confirmar = async () => {
    if (!completo || enviando) return;
    setEnviando(true);
    setErro('');
    const resultado = await aoConfirmar(codigo);
    if (resultado && !resultado.ok) {
      setErro(resultado.mensagem);
      setCodigo('');
      setEnviando(false);
    }
  };

  return html`
    <h1>Verificação em duas etapas</h1>
    <p class="c-mfa-texto">${recuperacao
    ? 'Digite um dos códigos de recuperação que você guardou. Cada um funciona uma vez.'
    : 'Abra o Microsoft Authenticator ou o Google Authenticator e digite o código de 6 números do Conecta.'}</p>
    <${Erro} texto=${erro} />
    <${CampoCodigo} id="mfa-login" valor=${codigo} aoMudar=${setCodigo} aoEnter=${confirmar} recuperacao=${recuperacao} />
    <button type="button" class="c-botao c-botao--principal" aria-busy=${enviando ? 'true' : null} disabled=${!completo || enviando || null} onClick=${confirmar}>
      ${enviando ? 'Confirmando…' : 'Confirmar e entrar'}
    </button>
    <button type="button" class="c-login-link c-mfa-link" onClick=${() => { setRecuperacao(!recuperacao); setCodigo(''); setErro(''); }}>
      ${recuperacao ? 'Usar o código do aplicativo' : 'Usar um código de recuperação'}
    </button>
    <button type="button" class="c-login-link c-mfa-link c-mfa-link--leve" onClick=${aoVoltar}>Voltar</button>
  `;
}

// 2a) QR code (ou chave manual) + primeiro código.
export function ConfigurarMfa({ token = '', codigoAtual = '', rotulo = 'Ativar e continuar', aoAtivar }) {
  const [dados, setDados] = useState(null);
  const [codigo, setCodigo] = useState('');
  const [erro, setErro] = useState('');
  const [enviando, setEnviando] = useState(false);
  const [copiado, copiar] = useCopiar();

  const iniciar = async () => {
    setErro('');
    try {
      setDados(await iniciarMfaApi(codigoAtual, token));
    } catch (error) {
      setErro(error?.message || 'Não foi possível iniciar a configuração.');
    }
  };
  useEffect(() => { iniciar(); }, []);

  const ativar = async () => {
    if (codigo.length !== 6 || enviando) return;
    setEnviando(true);
    setErro('');
    try {
      aoAtivar(await ativarMfaApi(codigo, token));
    } catch (error) {
      setErro(error?.message || 'Não foi possível ativar.');
      setCodigo('');
      setEnviando(false);
    }
  };

  if (!dados) {
    return html`
      <${Erro} texto=${erro} />
      ${erro
    ? html`<button type="button" class="c-botao c-botao--secundario" onClick=${iniciar}>Tentar de novo</button>`
    : html`<p class="c-mfa-texto" role="status">Carregando…</p>`}
    `;
  }

  const chave = (dados.secret.match(/.{1,4}/g) || []).join(' ');
  return html`
    <ol class="c-mfa-passos">
      <li><span class="c-mfa-num" aria-hidden="true">1</span><div class="c-mfa-passo"><span>Instale o <b>Microsoft Authenticator</b> ou o <b>Google Authenticator</b> no celular.</span></div></li>
      <li><span class="c-mfa-num" aria-hidden="true">2</span><div class="c-mfa-passo">
        ${dados.qr_svg
    ? html`<span>Escaneie o QR code no aplicativo.</span>
            <img class="c-mfa-qr" alt="QR code para o aplicativo autenticador" src=${`data:image/svg+xml;charset=utf-8,${encodeURIComponent(dados.qr_svg)}`} />
            <small class="c-mfa-texto">Sem câmera? Digite esta chave no aplicativo:</small>`
    : html`<span>No aplicativo, escolha inserir uma chave e digite:</span>`}
        <div class="c-mfa-chave">
          <span>${chave}</span>
          <button type="button" class="c-botao c-botao--texto c-botao--compacto" onClick=${() => copiar(dados.secret)}>
            <${Ic} nome=${copiado ? 'check-circle' : 'copy'} /><span aria-live="polite">${copiado ? 'Copiado' : 'Copiar'}</span>
          </button>
        </div>
      </div></li>
      <li><span class="c-mfa-num" aria-hidden="true">3</span><div class="c-mfa-passo">
        <${CampoCodigo} id="mfa-ativar" valor=${codigo} aoMudar=${setCodigo} aoEnter=${ativar} rotulo="Digite o código de 6 números que o aplicativo mostrar" />
      </div></li>
    </ol>
    <${Erro} texto=${erro} />
    <button type="button" class="c-botao c-botao--principal" aria-busy=${enviando ? 'true' : null} disabled=${codigo.length !== 6 || enviando || null} onClick=${ativar}>
      ${enviando ? 'Ativando…' : rotulo}
    </button>
  `;
}

// 2b) Códigos de recuperação, mostrados uma única vez.
export function CodigosRecuperacao({ codigos, rotulo = 'Entrar no Conecta', aoContinuar }) {
  const [guardei, setGuardei] = useState(false);
  const [copiado, copiar] = useCopiar();
  const imprimir = () => {
    document.body.classList.add('c-mfa-imprimindo');
    window.addEventListener('afterprint', () => document.body.classList.remove('c-mfa-imprimindo'), { once: true });
    window.print();
  };
  return html`
    <div class="c-faixa c-faixa--atencao"><${Ic} nome="warning" /><div class="c-faixa-txt"><p>Cada código funciona <b>uma vez</b> e só aparece agora. Use se perder o celular.</p></div></div>
    <div class="c-mfa-rec">${codigos.map((codigo) => html`<span key=${codigo}>${codigo}</span>`)}</div>
    <div class="c-mfa-acoes">
      <button type="button" class="c-botao c-botao--secundario" onClick=${() => copiar(codigos.join('\n'))}>
        <${Ic} nome=${copiado ? 'check-circle' : 'copy'} /><span aria-live="polite">${copiado ? 'Copiado' : 'Copiar'}</span>
      </button>
      <button type="button" class="c-botao c-botao--secundario" onClick=${imprimir}><${Ic} nome="printer" />Imprimir</button>
    </div>
    <label class="c-mfa-confere"><input type="checkbox" checked=${guardei} onChange=${(e) => setGuardei(e.target.checked)} /> Guardei meus códigos em local seguro</label>
    <button type="button" class="c-botao c-botao--principal" disabled=${!guardei || null} onClick=${aoContinuar}>${rotulo}</button>
  `;
}

// Primeiro acesso: não entra no sistema antes de concluir.
export function PrimeiroAcessoMfa({ token, aoEntrar, aoVoltar }) {
  const [resultado, setResultado] = useState(null);
  if (resultado) {
    return html`
      <h1>MFA ativado. Guarde seus códigos</h1>
      <${CodigosRecuperacao} codigos=${resultado.codigos_recuperacao} aoContinuar=${() => aoEntrar(resultado.sessao)} />
    `;
  }
  return html`
    <h1>Proteja sua conta com o MFA</h1>
    <div class="c-faixa c-faixa--informacao"><${Ic} nome="shield-check" /><div class="c-faixa-txt"><p>Seu perfil exige verificação em duas etapas. Leva 2 minutos.</p></div></div>
    <${ConfigurarMfa} token=${token} aoAtivar=${setResultado} />
    <button type="button" class="c-login-link c-mfa-link c-mfa-link--leve" onClick=${aoVoltar}>Voltar</button>
  `;
}

// Janela do próprio usuário: ativar, trocar de celular ou gerar novos códigos.
function JanelaMeuMfa({ acao, aoFechar }) {
  const [codigo, setCodigo] = useState('');
  const [codigoAtual, setCodigoAtual] = useState('');
  const [codigos, setCodigos] = useState(null);
  const [erro, setErro] = useState('');
  const [enviando, setEnviando] = useState(false);
  const titulo = { ativar: 'Ativar o MFA', reconfigurar: 'Trocar de celular', codigos: 'Gerar novos códigos' }[acao];

  const confirmar = async () => {
    if (codigo.length !== 6 || enviando) return;
    if (acao === 'reconfigurar') { setCodigoAtual(codigo); return; }
    setEnviando(true);
    setErro('');
    try {
      const resultado = await gerarCodigosMfaApi(codigo);
      setCodigos(resultado.codigos_recuperacao);
    } catch (error) {
      setErro(error?.message || 'Não foi possível gerar os códigos.');
      setCodigo('');
    } finally {
      setEnviando(false);
    }
  };

  let corpo;
  if (codigos) {
    corpo = html`<${CodigosRecuperacao} codigos=${codigos} rotulo="Concluir" aoContinuar=${aoFechar} />`;
  } else if (acao === 'ativar' || codigoAtual) {
    corpo = html`<${ConfigurarMfa} codigoAtual=${codigoAtual} rotulo="Ativar" aoAtivar=${(r) => setCodigos(r.codigos_recuperacao)} />`;
  } else {
    corpo = html`
      <${Erro} texto=${erro} />
      <${CampoCodigo} id="mfa-atual" valor=${codigo} aoMudar=${setCodigo} aoEnter=${confirmar} rotulo="Código atual do aplicativo" />
      <button type="button" class="c-botao c-botao--principal" aria-busy=${enviando ? 'true' : null} disabled=${codigo.length !== 6 || enviando || null} onClick=${confirmar}>Continuar</button>
    `;
  }
  return html`<${Janela} titulo=${titulo} tamanho="pequena" onClose=${aoFechar}><div class="c-janela-corpo c-mfa-janela">${corpo}</div><//>`;
}

// 3) Configurações › Ambiente › Segurança.
export function MeuMfa() {
  const [situacao, setSituacao] = useState(null);
  const [erro, setErro] = useState('');
  const [acao, setAcao] = useState('');
  const carregar = () => lerMeuMfa().then(setSituacao).catch((e) => setErro(e?.message || 'Não foi possível ler o MFA.'));
  useEffect(() => { carregar(); }, []);

  if (!situacao) {
    return html`<div class="c-ds c-mfa-cartao">${erro ? html`<${Erro} texto=${erro} />` : html`<p class="c-mfa-texto" role="status">Carregando…</p>`}</div>`;
  }
  const { ativo, obrigatorio, chave_configurada: chave } = situacao;
  return html`<div class="c-ds c-mfa-cartao">
    <div class="c-mfa-linha">
      <div>
        <h3>Verificação em duas etapas (MFA) <${Selo} tom=${ativo ? 'sucesso' : 'neutro'} icone=${ativo ? 'shield-check' : ''}>${ativo ? 'Ativado' : 'Desativado'}<//></h3>
        <p>Protege sua conta com um código do Microsoft ou Google Authenticator.</p>
      </div>
      ${!ativo && chave ? html`<button type="button" class="c-botao c-botao--secundario" onClick=${() => setAcao('ativar')}>Ativar</button>` : null}
    </div>
    ${!chave ? html`<div class="c-faixa c-faixa--atencao"><${Ic} nome="warning" /><div class="c-faixa-txt"><p>MFA indisponível neste servidor. Avise o TI.</p></div></div>` : null}
    ${obrigatorio ? html`<div class="c-faixa c-faixa--informacao"><${Ic} nome="lock" /><div class="c-faixa-txt"><p>Obrigatório para o seu perfil. Para desligar, peça ao TI.</p></div></div>` : null}
    ${ativo && chave ? html`
      <div class="c-mfa-linha">
        <div><h3>Códigos de recuperação</h3><p>${situacao.codigos_disponiveis} de ${situacao.codigos_total} ainda disponíveis.</p></div>
        <button type="button" class="c-botao c-botao--secundario" onClick=${() => setAcao('codigos')}>Gerar novos códigos</button>
      </div>
      <div class="c-mfa-linha">
        <div><h3>Trocar de celular</h3><p>Refaz o QR code. Pede seu código atual antes.</p></div>
        <button type="button" class="c-botao c-botao--secundario" onClick=${() => setAcao('reconfigurar')}>Reconfigurar</button>
      </div>` : null}
    ${acao ? html`<${JanelaMeuMfa} acao=${acao} aoFechar=${() => { setAcao(''); carregar(); }} />` : null}
  </div>`;
}

export const SELOS_MFA = {
  ativo: { tom: 'sucesso', rotulo: 'Ativo' },
  pendente: { tom: 'atencao', rotulo: 'Pendente' },
  dispensado: { tom: 'neutro', rotulo: 'Dispensado' },
  nao_exigido: { tom: 'neutro', rotulo: 'Não exigido' },
};

// 4) TI — Editar usuário.
export function MfaDoUsuario({ idUsuario, nome, nomePerfil, proprio, aoMudar }) {
  const [situacao, setSituacao] = useState(null);
  const [motivo, setMotivo] = useState('');
  const [erroMotivo, setErroMotivo] = useState('');
  const [erro, setErro] = useState('');
  const [aviso, setAviso] = useState('');
  const [confirmando, setConfirmando] = useState('');
  const [salvando, setSalvando] = useState(false);

  const carregar = () => lerMfaUsuario(idUsuario).then(setSituacao).catch((e) => setErro(e?.message || 'Não foi possível ler o MFA.'));
  useEffect(() => { setSituacao(null); setMotivo(''); setErro(''); setAviso(''); carregar(); }, [idUsuario]);

  const executar = async (chamada) => {
    setSalvando(true);
    setErro('');
    setAviso('');
    try {
      const resultado = await chamada();
      setAviso(resultado?.message || 'Salvo.');
      setMotivo('');
      await carregar();
      aoMudar?.();
    } catch (error) {
      setErro(error?.message || 'Não foi possível salvar.');
    } finally {
      setSalvando(false);
      setConfirmando('');
    }
  };

  const pedirConfirmacao = (tipo) => {
    if (motivo.trim().length < MOTIVO_MINIMO) {
      setErroMotivo(`Informe o motivo (mínimo de ${MOTIVO_MINIMO} caracteres).`);
      return;
    }
    setErroMotivo('');
    setConfirmando(tipo);
  };

  const alternarExigencia = (ligar) => {
    if (ligar) executar(() => definirExigenciaMfaUsuario(idUsuario, situacao.perfil_exige ? 'padrao' : 'exigido', motivo.trim()));
    else if (situacao.perfil_exige) pedirConfirmacao('dispensar');
    else executar(() => definirExigenciaMfaUsuario(idUsuario, 'padrao', motivo.trim()));
  };

  if (!situacao) {
    return html`<div class="c-mfa-cartao">${erro ? html`<${Erro} texto=${erro} />` : html`<p class="c-mfa-texto" role="status">Carregando MFA…</p>`}</div>`;
  }
  const selo = SELOS_MFA[situacao.estado] || SELOS_MFA.nao_exigido;
  const redefinido = situacao.redefinido_em ? new Date(situacao.redefinido_em).toLocaleDateString('pt-BR') : 'nunca';
  return html`<div class="c-mfa-cartao">
    <div class="c-mfa-linha">
      <div>
        <h3>Verificação em duas etapas <${Selo} tom=${selo.tom}>${situacao.estado === 'pendente' ? 'Pendente de configuração' : selo.rotulo}<//></h3>
        <p>Perfil: ${nomePerfil} (${situacao.perfil_exige ? 'exige' : 'não exige'} MFA). Última redefinição: ${redefinido}.</p>
      </div>
    </div>
    ${!situacao.chave_configurada ? html`<div class="c-faixa c-faixa--atencao"><${Ic} nome="warning" /><div class="c-faixa-txt"><p>MFA inativo no servidor: falta a chave RH_MFA_ENCRYPTION_KEY. Ninguém é obrigado a configurar.</p></div></div>` : null}
    ${proprio
    ? html`<p class="c-mfa-texto">Você não pode mudar o seu próprio MFA aqui. Peça a outra pessoa do TI.</p>`
    : html`
      <div class="c-mfa-linha">
        <div><h3>Exigir MFA desta pessoa</h3><p>Ao ligar, a pessoa configura no próximo login.</p></div>
        <label class="c-interruptor">
          <input type="checkbox" role="switch" checked=${situacao.exigido} disabled=${salvando || null}
            onClick=${(e) => { e.preventDefault(); alternarExigencia(!situacao.exigido); }} />
          ${situacao.exigido ? 'Exigido' : 'Não exigido'}
        </label>
      </div>
      <label class=${`c-campo ${erroMotivo ? 'c-campo--erro' : ''}`.trim()}>
        <span class="c-rotulo">Motivo (fica na auditoria)</span>
        <input class="c-entrada" placeholder="Ex.: perdeu o celular" maxlength="500" value=${motivo}
          aria-invalid=${erroMotivo ? 'true' : null}
          onInput=${(e) => { setMotivo(e.target.value); setErroMotivo(''); }}
          onKeyDown=${(e) => { if (e.key === 'Enter') e.preventDefault(); }} />
        ${erroMotivo ? html`<span class="c-erro" role="alert"><${Ic} nome="warning" />${erroMotivo}</span>` : null}
      </label>
      <div class="c-mfa-acoes">
        <button type="button" class="c-botao c-botao--secundario" disabled=${salvando || null} onClick=${() => pedirConfirmacao('zerar')}><${Ic} nome="arrow-counter-clockwise" />Zerar (reconfigura no próximo login)</button>
        <button type="button" class="c-botao c-botao--secundario" disabled=${salvando || null} onClick=${() => pedirConfirmacao('dispensar')}><${Ic} nome="lock-open" />Dispensar do MFA</button>
      </div>`}
    <${Erro} texto=${erro} />
    ${aviso ? html`<p class="c-mfa-texto" role="status">${aviso}</p>` : null}
    ${confirmando ? html`<${Janela} titulo=${confirmando === 'zerar' ? `Zerar o MFA de ${nome}?` : `Dispensar ${nome} do MFA?`} tamanho="pequena" onClose=${() => { if (!salvando) setConfirmando(''); }}>
      <div class="c-janela-corpo"><p>${confirmando === 'zerar'
    ? 'A pessoa configura de novo no próximo login. Os códigos de recuperação deixam de valer.'
    : 'A pessoa fica sem MFA. Os códigos de recuperação deixam de valer.'}</p></div>
      <div class="c-janela-rodape">
        <button type="button" class="c-botao c-botao--secundario" disabled=${salvando || null} onClick=${() => setConfirmando('')}>Cancelar</button>
        <button type="button" class="c-botao c-botao--perigo" aria-busy=${salvando ? 'true' : null} disabled=${salvando || null}
          onClick=${() => executar(() => (confirmando === 'zerar'
    ? redefinirMfaUsuario(idUsuario, motivo.trim())
    : definirExigenciaMfaUsuario(idUsuario, 'dispensado', motivo.trim())))}>
          ${confirmando === 'zerar' ? 'Zerar' : 'Dispensar'}
        </button>
      </div>
    <//>` : null}
  </div>`;
}

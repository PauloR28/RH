import { html, useEffect, useState } from '../../infraestrutura-react.js';
import { Ic } from '../../ui/components/ds.js?v=20261208-treinamento-provas';
import {
  OPCOES_SOM_CHAT,
  gravarAvisoChat,
  gravarSomChat,
  lerAvisosChat,
  lerSomChat,
  ouvirSomChat,
  pedirPermissaoNotificacao,
  permissaoNotificacao,
} from '../../shared/chat-notificacoes.js?v=20261208-treinamento-provas';
import { useChatEstado } from '../../shared/chat-tempo-real.js?v=20261208-treinamento-provas';

// Avisos de mensagem nova do Chat (visual aprovado pelo Paulo em 30/11/2026). Saíram do menu da conversa:
// - Sem faixa na conversa (Paulo, 01/12): no primeiro clique/tecla o próprio navegador pergunta (chat-notificacoes.js).
// - BlocoAvisosChat: preferências (notificação do navegador e som) na aba Notificações de Configurações de Perfil.
// A permissão do navegador só é pedida por um clique; preferências por login no localStorage (chat-notificacoes.js).


// Login das chaves de preferência: o mesmo que o chat usa para avisar (eu.login do servidor); sem o chat carregado, o da sessão.
export function BlocoAvisosChat({ controlador }) {
  const chat = useChatEstado();
  const login = chat.eu?.login || controlador?.estado?.usuarioAutenticado || '';
  const [prefs, setPrefs] = useState(() => lerAvisosChat(login));
  const [permissao, setPermissao] = useState(() => permissaoNotificacao());
  const [som, setSom] = useState(() => lerSomChat(login));
  useEffect(() => { setPrefs(lerAvisosChat(login)); setSom(lerSomChat(login)); }, [login]);
  const mudarSom = (mudanca) => {
    gravarSomChat(login, mudanca);
    setSom(lerSomChat(login));
  };

  const alternarNotificacao = async (ligar) => {
    gravarAvisoChat(login, 'notificacao', ligar);
    setPrefs(lerAvisosChat(login));
    if (ligar && permissaoNotificacao() === 'default') setPermissao(await pedirPermissaoNotificacao());
  };
  const alternarSom = (ligar) => {
    gravarAvisoChat(login, 'som', ligar);
    setPrefs(lerAvisosChat(login));
  };
  const semNotificacao = permissao === 'indisponivel' || permissao === 'denied';
  // Mesma peça das outras linhas desta aba (interruptor process-switch, título e explicação), sem redesenhar a tela.
  const linha = (titulo, explicacao, marcado, aoMudar, desligado = false) => html`<div class="settings-notif-row">
    <label class="process-switch-row settings-notif-toggle">
      <input type="checkbox" role="switch" checked=${marcado} disabled=${desligado || null} onChange=${(e) => aoMudar(e.target.checked)} />
      <span class="process-switch-visual"></span>
      <span><strong>${titulo}</strong><small>${explicacao}</small></span>
    </label>
  </div>`;
  return html`<div class="settings-ambiente-section c-chat-bloco-avisos">
    <h3>Chat</h3>
    <p class="settings-notifications-hint">Vale para todas as conversas, neste navegador.</p>
    <div class="settings-notif-list">
      ${linha('Notificações do navegador', 'Avisa mensagens novas mesmo com o chat fechado (só quem mandou e onde, nunca o texto).',
        prefs.notificacao && permissao === 'granted', alternarNotificacao, semNotificacao)}
      ${linha('Som de mensagem nova', 'Um som curto quando chega mensagem de outra pessoa.', prefs.som, alternarSom)}
    </div>
    <div class="c-chat-som">
      <label class="c-campo">
        <span class="c-rotulo">Som</span>
        <select class="c-entrada c-entrada--compacta" value=${som.tipo} disabled=${!prefs.som || null}
          onChange=${(e) => mudarSom({ tipo: e.target.value })}>
          ${OPCOES_SOM_CHAT.map((o) => html`<option key=${o.valor} value=${o.valor}>${o.nome}</option>`)}
        </select>
      </label>
      <label class="c-campo c-chat-som-volume">
        <span class="c-rotulo">Volume <output>${som.volume}%</output></span>
        <input type="range" min="0" max="100" step="5" value=${som.volume} disabled=${!prefs.som || null}
          aria-valuetext=${`${som.volume}%`}
          onInput=${(e) => setSom((atual) => ({ ...atual, volume: Number(e.target.value) }))}
          onChange=${(e) => mudarSom({ volume: e.target.value })} />
      </label>
      <button type="button" class="c-botao c-botao--secundario c-botao--compacto" disabled=${!prefs.som || null}
        onClick=${() => ouvirSomChat(som.tipo, som.volume)}><${Ic} nome="bell-ringing" /> Ouvir</button>
    </div>
    <div class="c-faixa c-faixa--atencao"><${Ic} nome="warning" /><div class="c-faixa-txt"><p>${permissao === 'indisponivel'
      ? 'Este navegador não mostra notificações.'
      : typeof window !== 'undefined' && window.isSecureContext === false
        ? 'O navegador só mostra notificações quando o Conecta é aberto por endereço seguro (https).'
      : 'Se o navegador bloquear, libere nas configurações do navegador (cadeado ao lado do endereço).'}</p></div></div>
  </div>`;
}

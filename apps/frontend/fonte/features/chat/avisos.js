import { html, useEffect, useState } from '../../infraestrutura-react.js';
import { Ic } from '../../ui/components/ds.js?v=20261106-wfm';
import {
  gravarAvisoChat,
  lerAvisosChat,
  pedirPermissaoNotificacao,
  permissaoNotificacao,
} from '../../shared/chat-notificacoes.js?v=20261201-chat-r10';
import { useChatEstado } from '../../shared/chat-tempo-real.js?v=20261201-chat-r10';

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
  useEffect(() => { setPrefs(lerAvisosChat(login)); }, [login]);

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
    <div class="c-faixa c-faixa--atencao"><${Ic} nome="warning" /><div class="c-faixa-txt"><p>${permissao === 'indisponivel'
      ? 'Este navegador não mostra notificações.'
      : 'Se o navegador bloquear, libere nas configurações do navegador (cadeado ao lado do endereço).'}</p></div></div>
  </div>`;
}

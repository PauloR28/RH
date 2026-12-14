import { html, useEffect } from '../../infraestrutura-react.js';
import { IconeSvg } from '../icone.js';
import { iconeChatValido } from '../../features/chat/icones.js?v=20261214-abas-escalas';
import { montarCaminhoDaTela } from '../../rotas.js';
import { iniciarChat, pararChat, totalNaoLidas, useChatEstado } from '../../shared/chat-tempo-real.js?v=20261214-abas-escalas';

// Ícone do Chat no topo (ao lado do menu do usuário, onde ficam os Avisos), em todas as telas da moldura.
// Ponto vermelho quando há mensagem não lida em algum canal. Só aparece para quem tem `chat.usar` E tem algum canal ligado
// (a função Chat começa desligada em cada Unidade); o servidor confere tudo.
export function BotaoChatTopo({ controlador, ativo = false }) {
  const pode = Boolean(controlador?.possuiPermissao?.('chat.usar'));
  const chat = useChatEstado();
  useEffect(() => {
    if (pode) iniciarChat();
    else pararChat();
  }, [pode]);
  // Sem canal (função Chat desligada em todas as Unidades da pessoa): o ícone não aparece.
  if (!pode || !chat.canais.length) return null;
  const total = totalNaoLidas(chat);
  const rotulo = total ? `Chat, ${total} ${total === 1 ? 'mensagem não lida' : 'mensagens não lidas'}` : 'Chat';
  const href = (() => {
    try {
      return montarCaminhoDaTela('screen-chat') || '#';
    } catch {
      return '#';
    }
  })();
  const abrir = (evento) => {
    if (evento.defaultPrevented || evento.button !== 0 || evento.metaKey || evento.ctrlKey || evento.shiftKey || evento.altKey) return;
    evento.preventDefault();
    controlador.irParaTelaProtegida('screen-chat');
  };
  return html`<a class="c-topo-icone c-topo-chat" href=${href} aria-label=${rotulo} title=${rotulo}
    aria-current=${ativo ? 'page' : null} onClick=${abrir}>
    <span class="c-ic" aria-hidden="true">${IconeSvg(iconeChatValido(chat.icone))}</span>
    ${total ? html`<span class="c-ponto" aria-hidden="true"></span>` : null}
  </a>`;
}

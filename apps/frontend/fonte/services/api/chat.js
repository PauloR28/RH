import { requisitar } from './core.js';

// Chat interno (Etapa 1, 13/11/2026). Regras, escopo de Unidade e quem envia ficam no servidor (/chat/*).
const JSON_HEADERS = { 'Content-Type': 'application/json' };
const q = encodeURIComponent;

export const listarCanaisChat = () => requisitar('/chat/canais', { method: 'GET' });
export const listarMensagensChat = (idCanal, antesDe = null) =>
  requisitar(`/chat/canais/${q(idCanal)}/mensagens${antesDe ? `?antes_de=${q(antesDe)}` : ''}`, { method: 'GET' });
export const enviarMensagemChat = (idCanal, texto, respondeA = null) =>
  requisitar(`/chat/canais/${q(idCanal)}/mensagens`, { method: 'POST', headers: JSON_HEADERS, body: JSON.stringify({ texto, responde_a: respondeA }) });
export const marcarLidoChat = (idCanal, ateId = null) =>
  requisitar(`/chat/canais/${q(idCanal)}/lido`, { method: 'POST', headers: JSON_HEADERS, body: JSON.stringify({ ate_id: ateId }) });

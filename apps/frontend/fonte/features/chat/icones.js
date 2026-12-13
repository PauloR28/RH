// Ícone do Chat no topo (13/dez/2026): o Administrador escolhe um por operação. Só nomes do catálogo Phosphor do Conecta;
// o servidor confere a mesma lista (services/chat_regras.py) e nome fora dela volta ao padrão.
export const ICONE_CHAT_PADRAO = 'chat-circle';
export const ICONES_CHAT = [
  ['chat-circle', 'Balão (padrão)'],
  ['chat-text', 'Balão com texto'],
  ['headset', 'Fone'],
  ['megaphone', 'Megafone'],
  ['smiley', 'Carinha'],
  ['paper-plane-tilt', 'Aviãozinho'],
  ['lightning', 'Raio'],
  ['star', 'Estrela'],
];
export const iconeChatValido = (nome) => (ICONES_CHAT.some(([n]) => n === nome) ? nome : ICONE_CHAT_PADRAO);

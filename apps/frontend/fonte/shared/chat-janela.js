import { useEffect, useState } from '../infraestrutura-react.js';

// Janela flutuante do Chat e lista lateral fixa (amostra aprovada pelo Paulo em 27/11/2026).
// Estado da janela fica em memória (vale para a aba inteira, atravessa a troca de tela); as preferências de cada pessoa
// (lista aberta/recolhida, tamanho da janela) ficam no localStorage com o login no nome da chave.

const estado = { modo: 'minimizada', canal: null }; // modo: 'minimizada' | 'aberta'
const ouvintes = new Set();

function avisar() {
  const copia = { ...estado };
  ouvintes.forEach((fn) => fn(copia));
}

export function useJanelaChat() {
  const [atual, setAtual] = useState(() => ({ ...estado }));
  useEffect(() => {
    ouvintes.add(setAtual);
    setAtual({ ...estado });
    return () => ouvintes.delete(setAtual);
  }, []);
  return atual;
}

/** Sair/trocar de login: a janela volta ao começo (minimizada, sem conversa). */
export function zerarJanelaChat() {
  estado.modo = 'minimizada';
  estado.canal = null;
  avisar();
}

/** Conversa aberta por último na janela: "Abrir em tela cheia" começa por ela. */
export const conversaDaJanela = () => estado.canal;

// Atalho "Novo canal" (01/12/2026): quem clica na lista lateral ou na tela cheia vai para Tecnologia > Chat, que abre a
// janela Novo canal. O pedido fica guardado (a tela pode ainda não estar montada) e também avisa a tela já aberta.
export const EVENTO_NOVO_CANAL = 'conecta:chat-novo-canal';
let pedidoNovoCanal = false;
export function pedirNovoCanal() {
  pedidoNovoCanal = true;
  window.dispatchEvent(new CustomEvent(EVENTO_NOVO_CANAL));
}
export function consumirPedidoNovoCanal() {
  const havia = pedidoNovoCanal;
  pedidoNovoCanal = false;
  return havia;
}

/** Abre a conversa na janela flutuante (vinda da lista lateral ou das abas da própria janela). */
export function abrirNaJanela(idCanal) {
  estado.canal = idCanal;
  estado.modo = 'aberta';
  avisar();
}
export function restaurarJanela() {
  estado.modo = 'aberta';
  avisar();
}
export function minimizarJanela() {
  estado.modo = 'minimizada';
  avisar();
}
/** X da janela (30/11/2026): fecha a conversa e deixa só o botão redondo (que abre a primeira conversa de novo). */
export function fecharJanela() {
  estado.modo = 'minimizada';
  estado.canal = null;
  avisar();
}

const chave = (login, nome) => `conecta:chat:${String(login || 'anonimo').toLowerCase()}:${nome}`;

export function lerPreferenciaChat(login, nome, padrao) {
  try {
    const bruto = window.localStorage.getItem(chave(login, nome));
    return bruto === null ? padrao : JSON.parse(bruto);
  } catch {
    return padrao;
  }
}

export function gravarPreferenciaChat(login, nome, valor) {
  try {
    window.localStorage.setItem(chave(login, nome), JSON.stringify(valor));
  } catch {
    // Navegador sem localStorage (modo privado restrito): a preferência vale só até recarregar.
  }
}

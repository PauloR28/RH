import { verImagemAnexoChat } from '../services/api/chat.js?v=20261208-treinamento-provas';

// Imagens do Chat já baixadas nesta sessão (30/11/2026): trocar de conversa e voltar não baixa de novo.
// Guarda até LIMITE endereços locais (blob:); o mais antigo sai e é liberado. pararChat (sair/trocar de login) limpa tudo.

const LIMITE = 30;
const guardadas = new Map(); // id do anexo -> Promise<string> (endereço blob:)

function liberar(promessa) {
  promessa.then((url) => URL.revokeObjectURL(url)).catch(() => {});
}

/** Endereço local da imagem do anexo (pede ao servidor só na primeira vez). */
export function imagemDoAnexoChat(idAnexo) {
  const id = Number(idAnexo);
  if (guardadas.has(id)) {
    const existente = guardadas.get(id);
    guardadas.delete(id); // reordena: usado agora = mais novo
    guardadas.set(id, existente);
    return existente;
  }
  const promessa = verImagemAnexoChat(id).then(({ blob }) => URL.createObjectURL(blob));
  promessa.catch(() => guardadas.delete(id)); // falhou: a próxima tentativa pede de novo
  guardadas.set(id, promessa);
  while (guardadas.size > LIMITE) {
    const [maisAntigo, antiga] = guardadas.entries().next().value;
    guardadas.delete(maisAntigo);
    liberar(antiga);
  }
  return promessa;
}

export function limparImagensChat() {
  guardadas.forEach(liberar);
  guardadas.clear();
}

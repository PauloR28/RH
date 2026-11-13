import { html } from '../../infraestrutura-react.js';
import { Ic, Selo } from '../../ui/components/ds.js?v=20261106-wfm';
import { baixarAnexoChat } from '../../services/api/chat.js';

// Anexos do Chat (Etapa 3, desenho aprovado): chip na mensagem, regras de tipo/tamanho conferidas antes de enviar
// (o servidor confere de novo, pelo conteúdo) e abertura/download pela API (que confere se a pessoa vê o canal).

const MB = 1024 * 1024;
export const EXTENSOES_IMAGEM = ['.jpg', '.jpeg', '.png', '.webp'];
export const EXTENSOES_DOCUMENTO = ['.pdf', '.doc', '.docx'];
export const ACEITA = [...EXTENSOES_IMAGEM, ...EXTENSOES_DOCUMENTO].join(',');
const LIMITE_IMAGEM = 5 * MB;
const LIMITE_DOCUMENTO = 10 * MB;

const extensao = (nome) => (String(nome || '').match(/\.[^.]+$/)?.[0] || '').toLowerCase();

export function tamanhoLegivel(bytes) {
  const n = Number(bytes) || 0;
  if (n >= MB) return `${(n / MB).toLocaleString('pt-BR', { maximumFractionDigits: 1 })} MB`;
  return `${Math.max(1, Math.round(n / 1024))} KB`;
}

export const tipoLegivel = (nome) => extensao(nome).replace('.', '').replace('jpeg', 'jpg').toUpperCase();
const ehImagem = (nome) => EXTENSOES_IMAGEM.includes(extensao(nome));

/** Erro em texto claro antes de enviar, ou '' quando o arquivo pode seguir. */
export function erroDoArquivo(arquivo) {
  const ext = extensao(arquivo?.name);
  if (!EXTENSOES_IMAGEM.includes(ext) && !EXTENSOES_DOCUMENTO.includes(ext)) {
    return 'Tipo de arquivo não aceito. Envie JPG, PNG, WEBP, PDF, DOC ou DOCX.';
  }
  const imagem = EXTENSOES_IMAGEM.includes(ext);
  const limite = imagem ? LIMITE_IMAGEM : LIMITE_DOCUMENTO;
  if ((arquivo.size || 0) > limite) return `Arquivo maior que ${limite / MB} MB (${imagem ? 'imagem' : 'documento'}).`;
  if (!arquivo.size) return 'Arquivo vazio.';
  return '';
}

// PDF e imagem abrem numa aba nova; DOC/DOCX baixam com o nome original. A aba é aberta já no clique (antes da resposta)
// para o navegador não tratar como janela indesejada.
export async function abrirAnexo(anexo) {
  const inline = ehImagem(anexo.nome) || extensao(anexo.nome) === '.pdf';
  const aba = inline ? window.open('', '_blank') : null;
  try {
    const { blob } = await baixarAnexoChat(anexo.id);
    const url = URL.createObjectURL(blob);
    if (aba) {
      aba.location.href = url;
    } else {
      const link = document.createElement('a');
      link.href = url;
      link.download = anexo.nome;
      document.body.appendChild(link);
      link.click();
      link.remove();
    }
    setTimeout(() => URL.revokeObjectURL(url), 60000);
  } catch (erro) {
    aba?.close();
    throw erro;
  }
}

export function AnexoNaMensagem({ anexo, aoAbrir }) {
  const liberado = anexo.situacao === 'liberado';
  const conteudo = html`
    <${Ic} nome=${ehImagem(anexo.nome) ? 'image' : 'file-text'} />
    <span class="c-chat-anexo-nome">${anexo.nome}</span>
    <span class="c-ajuda">${tipoLegivel(anexo.nome)} · ${tamanhoLegivel(anexo.tamanho)}</span>
    ${anexo.situacao === 'analise' ? html`<${Selo} tom="neutro">Em análise</${Selo}>` : null}
    ${anexo.situacao === 'bloqueado' ? html`<${Selo} tom="perigo">Arquivo bloqueado</${Selo}>` : null}`;
  return liberado
    ? html`<button type="button" class="c-chat-anexo" title=${`Abrir ${anexo.nome}`} onClick=${() => aoAbrir(anexo)}>${conteudo}</button>`
    : html`<span class="c-chat-anexo" aria-disabled="true"
        title=${anexo.situacao === 'bloqueado' ? 'O antivírus bloqueou este arquivo.' : 'O arquivo está sendo analisado pelo antivírus.'}>${conteudo}</span>`;
}

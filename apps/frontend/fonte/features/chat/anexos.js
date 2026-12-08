import { html, useEffect, useRef, useState } from '../../infraestrutura-react.js';
import { Ic, Janela, Selo } from '../../ui/components/ds.js?v=20261208-treinamento-provas';
import { baixarAnexoChat } from '../../services/api/chat.js?v=20261208-treinamento-provas';
import { imagemDoAnexoChat } from '../../shared/chat-imagens.js?v=20261208-treinamento-provas';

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
/** Imagem já liberada pelo antivírus: aparece em miniatura no balão (30/11/2026). */
export const ehImagemLiberada = (anexo) => Boolean(anexo) && anexo.situacao === 'liberado' && ehImagem(anexo.nome);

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
    <b class="c-chat-anexo-nome">${anexo.nome}</b>
    <span>${tipoLegivel(anexo.nome)} · ${tamanhoLegivel(anexo.tamanho)}</span>
    ${anexo.situacao === 'analise' ? html`<${Selo} tom="neutro">Em análise</${Selo}>` : null}
    ${anexo.situacao === 'bloqueado' ? html`<${Selo} tom="perigo">Arquivo bloqueado</${Selo}>` : null}`;
  return liberado
    ? html`<button type="button" class="c-chat-anexo" title=${`Abrir ${anexo.nome}`} onClick=${() => aoAbrir(anexo)}>${conteudo}</button>`
    : html`<span class="c-chat-anexo" aria-disabled="true"
        title=${anexo.situacao === 'bloqueado' ? 'O antivírus bloqueou este arquivo.' : 'O arquivo está sendo analisado pelo antivírus.'}>${conteudo}</span>`;
}

// ─── Imagem anexada em miniatura + visor (amostra aprovada pelo Paulo em 30/11/2026) ───
// A imagem vem da API com a sessão (GET /chat/anexos/{id}?miniatura=1, que confere se a pessoa vê o canal e audita como
// "anexo_visualizado") e vira um endereço local (blob:) guardado na sessão (shared/chat-imagens.js, até 30, limpo ao sair).
// Só baixa quando a mensagem chega perto da área visível da lista. Baixar pede de novo ao servidor ("anexo_baixado").

function useImagemDoAnexo(idAnexo, carregar) {
  const [estado, setEstado] = useState({ url: '', erro: false });
  useEffect(() => {
    if (!carregar) return undefined;
    let vivo = true;
    imagemDoAnexoChat(idAnexo)
      .then((url) => { if (vivo) setEstado({ url, erro: false }); })
      .catch(() => { if (vivo) setEstado({ url: '', erro: true }); });
    return () => { vivo = false; };
  }, [idAnexo, carregar]);
  return estado;
}

function useQuandoVisivel(ref) {
  const [visivel, setVisivel] = useState(false);
  useEffect(() => {
    const alvo = ref.current;
    if (visivel || !alvo) return undefined;
    if (typeof IntersectionObserver === 'undefined') {
      setVisivel(true);
      return undefined;
    }
    const observador = new IntersectionObserver((entradas) => {
      if (entradas.some((e) => e.isIntersecting)) {
        setVisivel(true);
        observador.disconnect();
      }
    }, { rootMargin: '200px 0px' });
    observador.observe(alvo);
    return () => observador.disconnect();
  }, [visivel]);
  return visivel;
}

function quandoEnviada(iso) {
  if (!iso) return '';
  const data = new Date(iso);
  const hora = data.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' });
  const hoje = new Date();
  const ontem = new Date();
  ontem.setDate(hoje.getDate() - 1);
  if (data.toDateString() === hoje.toDateString()) return `hoje ${hora}`;
  if (data.toDateString() === ontem.toDateString()) return `ontem ${hora}`;
  return `${data.toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit', year: 'numeric' })} ${hora}`;
}

async function baixarAnexo(anexo) {
  const { blob } = await baixarAnexoChat(anexo.id);
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = anexo.nome;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 60000);
}

/** Modal com a imagem grande: nome, quem enviou · hora · tamanho, Baixar e fechar (X, Esc ou clique fora). */
export function VisorImagem({ anexo, url, autor, criadoEm, aoFechar }) {
  const meta = [autor, quandoEnviada(criadoEm), tamanhoLegivel(anexo.tamanho)].filter(Boolean).join(' · ');
  const [baixando, setBaixando] = useState(false);
  const [erro, setErro] = useState('');
  const baixar = async () => {
    setBaixando(true);
    setErro('');
    try {
      await baixarAnexo(anexo);
    } catch (e) {
      setErro(e?.message || 'Não foi possível baixar o arquivo.');
    } finally {
      setBaixando(false);
    }
  };
  return html`<${Janela} titulo=${anexo.nome} rotulo=${`Imagem ${anexo.nome}`} tamanho="grande" onClose=${aoFechar}>
    <span class="c-chat-visor-acoes">
      <span class="c-ajuda" role=${erro ? 'alert' : null}>${erro || meta}</span>
      <button type="button" class="c-botao c-botao--secundario c-botao--compacto" onClick=${baixar} aria-busy=${baixando ? 'true' : null}
        disabled=${baixando || null} aria-label=${`Baixar ${anexo.nome}`}><${Ic} nome="download" />${baixando ? 'Baixando…' : 'Baixar'}</button>
    </span>
    <div class="c-chat-visor-corpo"><img src=${url} alt=${anexo.nome} /></div>
  </${Janela}>`;
}

/** Imagem liberada no balão: miniatura (até 240×160) + "nome · tipo · tamanho"; clicar abre o visor. Se a imagem não
 *  carregar, volta ao chip de anexo de sempre (que abre/baixa pela API). */
export function MiniaturaImagem({ anexo, autor, criadoEm, aoAbrir }) {
  const caixa = useRef(null);
  const visivel = useQuandoVisivel(caixa);
  const { url, erro } = useImagemDoAnexo(anexo.id, visivel);
  const [aberto, setAberto] = useState(false);
  if (erro) return html`<${AnexoNaMensagem} anexo=${anexo} aoAbrir=${aoAbrir} />`;
  return html`
    <button type="button" ref=${caixa} class=${`c-chat-miniatura${url ? '' : ' c-chat-miniatura--carregando'}`} title=${`Ampliar ${anexo.nome}`}
      aria-label=${`Ampliar a imagem ${anexo.nome}`} disabled=${!url || null} onClick=${() => setAberto(true)}>
      ${url ? html`<img src=${url} alt=${anexo.nome} />` : html`<span class="c-esqueleto" aria-hidden="true"></span>`}
    </button>
    <span class="c-chat-miniatura-info">${anexo.nome} · ${tipoLegivel(anexo.nome)} · ${tamanhoLegivel(anexo.tamanho)}</span>
    ${aberto && url ? html`<${VisorImagem} anexo=${anexo} url=${url} autor=${autor} criadoEm=${criadoEm} aoFechar=${() => setAberto(false)} />` : null}`;
}

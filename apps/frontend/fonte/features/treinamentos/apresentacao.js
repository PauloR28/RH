// Apresentação por módulo e chamada (presença e liberação de prova gravadas no servidor).
import { html, useEffect, useState } from '../../infraestrutura-react.js?v=20261208-treinamento-provas';
import { IconeSvg } from '../../ui/icone.js?v=20261208-treinamento-provas';
import {
  baixarImagemSecaoModulo,
  baixarVideoModulo,
  lerChamadaModulo,
  lerTrilhaOnboarding,
  salvarChamadaModulo,
} from '../../services/api/onboarding.js?v=20261208-treinamento-provas';

// Texto do editor: só as formatações da barra viram elementos; nada de HTML, atributo ou script é injetado.
const TAGS_TEXTO = new Set(['b', 'strong', 'i', 'em', 'u', 's', 'strike', 'ul', 'ol', 'li', 'p', 'div', 'br', 'span', 'font']);
const TAMANHOS = { 2: '0.8em', 3: '0.9em', 4: '1em', 5: '1.15em', 6: '1.5em' };
const COR_VALIDA = /^(#[0-9a-f]{3,8}|rgba?\([\d\s.,]+\))$/i;

function converter(no, chave) {
  if (no.nodeType === 3) return no.textContent;
  if (no.nodeType !== 1) return null;
  const nome = no.tagName.toLowerCase();
  if (['script', 'style', 'iframe', 'object', 'template'].includes(nome)) return null;
  const filhos = Array.from(no.childNodes).map(converter);
  if (!TAGS_TEXTO.has(nome)) return filhos;
  if (nome === 'br') return html`<br key=${chave} />`;
  const cor = no.getAttribute('color') || no.style.color;
  const estilo = {};
  if (COR_VALIDA.test(cor || '')) estilo.color = cor;
  if (TAMANHOS[no.getAttribute('size')]) estilo.fontSize = TAMANHOS[no.getAttribute('size')];
  const tag = nome === 'font' ? 'span' : nome;
  return html`<${tag} key=${chave} style=${estilo}>${filhos}</${tag}>`;
}

function TextoRico({ valor }) {
  if (!valor) return null;
  const corpo = new DOMParser().parseFromString(String(valor), 'text/html').body;
  return html`<div class="tw-rico">${Array.from(corpo.childNodes).map(converter)}</div>`;
}

const linkSeguro = (url) => (/^https?:\/\//i.test(String(url || '').trim()) ? String(url).trim() : '');
const Link = ({ url, texto }) => (linkSeguro(url)
  ? html`<p><a href=${linkSeguro(url)} target="_blank" rel="noopener noreferrer">${texto || url}</a></p>`
  : null);

// Arquivo protegido por login: baixa e mostra como URL local.
function useArquivoLocal(chave, baixar) {
  const [estado, setEstado] = useState({ url: '', erro: false });
  useEffect(() => {
    let criada = '';
    let ativo = true;
    setEstado({ url: '', erro: false });
    if (!chave) return undefined;
    baixar()
      .then((arquivo) => {
        if (!ativo) return;
        criada = URL.createObjectURL(arquivo.blob);
        setEstado({ url: criada, erro: false });
      })
      .catch(() => ativo && setEstado({ url: '', erro: true }));
    return () => {
      ativo = false;
      if (criada) URL.revokeObjectURL(criada);
    };
  }, [chave]);
  return estado;
}

function Imagem({ origem }) {
  const interna = String(origem).match(/^\/onboarding\/secoes-imagens\/([A-Za-z0-9._-]+)$/)?.[1];
  const { url, erro } = useArquivoLocal(interna, () => baixarImagemSecaoModulo(interna));
  const fonte = interna ? url : linkSeguro(origem);
  if (erro) return html`<p class="c-ajuda">Não foi possível abrir a imagem.</p>`;
  return fonte ? html`<img class="tw-imagem" src=${fonte} alt="" />` : null;
}

function Video({ modulo }) {
  const { url, erro } = useArquivoLocal(modulo.id_item, () => baixarVideoModulo(modulo.id_item));
  if (erro) return html`<p class="c-ajuda">Não foi possível abrir o vídeo.</p>`;
  return url ? html`<video class="tw-video" src=${url} controls></video>` : html`<p class="c-ajuda">Carregando o vídeo...</p>`;
}

function ConteudoModulo({ modulo }) {
  const tabela = modulo.tabela;
  return html`
    ${modulo.subtitulo ? html`<h4>${modulo.subtitulo}</h4>` : null}
    <${TextoRico} valor=${modulo.texto_principal || modulo.descricao} />
    ${(modulo.secoes || []).map((secao, i) => html`
      <section key=${i}>
        ${secao.subtitulo ? html`<h4>${secao.subtitulo}</h4>` : null}
        <${TextoRico} valor=${secao.texto} />
        ${(secao.imagens || []).map((origem, n) => html`<${Imagem} key=${n} origem=${origem} />`)}
        ${secao.dica ? html`<p class="tw-dica"><strong>Dica:</strong> ${secao.dica}</p>` : null}
        <${Link} url=${secao.link} />
      </section>`)}
    ${modulo.video_nome_original ? html`<${Video} modulo=${modulo} />` : null}
    <${Link} url=${modulo.conteudo_url} />
    ${tabela?.colunas?.length ? html`
      <table class="c-tabela c-tabela--compacta">
        <thead><tr>${tabela.colunas.map((coluna, i) => html`<th key=${i}>${coluna}</th>`)}</tr></thead>
        <tbody>${(tabela.linhas || []).map((linha, i) => html`<tr key=${i}>${linha.map((celula, j) => html`<td key=${j}>${celula}</td>`)}</tr>`)}</tbody>
      </table>` : null}
    ${modulo.dica_texto ? html`<p class="tw-dica"><strong>Dica:</strong> ${modulo.dica_texto}</p>` : null}
    ${(modulo.saiba_mais || []).map((item, i) => (item.tipo === 'link'
      ? html`<${Link} key=${i} url=${item.url} texto=${item.texto} />`
      : html`<p key=${i} class="tw-dica">${item.texto}</p>`))}`;
}

// Uma cor por treinamento, estável pelo id (sem a cor de perigo).
export const corTreinamento = (idTrilha) => `tw-cor-${(Number(idTrilha) || 0) % 4}`;
const TIPOS_NA_TELA = { pdf: 'application/pdf', png: 'image/png', jpg: 'image/jpeg', jpeg: 'image/jpeg' };
const tipoNaTela = (anexo) => TIPOS_NA_TELA[String(anexo.nome_arquivo_original).split('.').pop().toLowerCase()];
const hoje = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);

function Chamada({ corClasse, modulo, indice, idOnboarding, onVoltar, onSalvar }) {
  const [dados, setDados] = useState(null);
  const [data, setData] = useState(hoje);
  const [busca, setBusca] = useState('');
  const [presentes, setPresentes] = useState({});
  const [liberadas, setLiberadas] = useState({});
  const [erro, setErro] = useState('');
  const [salvando, setSalvando] = useState(false);
  const [avisos, setAvisos] = useState([]);
  useEffect(() => {
    let ativo = true;
    lerChamadaModulo(modulo.id_item, idOnboarding)
      .then((resposta) => {
        if (!ativo) return;
        setDados(resposta);
        if (resposta.data_modulo) setData(resposta.data_modulo);
        setPresentes(Object.fromEntries(resposta.participantes.map((p) => [p.id_onboarding, p.presente])));
      })
      .catch((e) => ativo && setErro(e?.message || 'Não foi possível carregar a chamada.'));
    return () => { ativo = false; };
  }, [modulo.id_item, idOnboarding]);

  const participantes = dados?.participantes || [];
  const temProva = !!dados?.tem_prova;
  const filtrados = participantes.filter((p) => p.nome.toLocaleLowerCase('pt-BR').includes(busca.toLocaleLowerCase('pt-BR')));
  const liberada = (p) => p.prova_liberada || !!liberadas[p.id_onboarding];
  const podeLiberar = (p) => p.tem_usuario && !!presentes[p.id_onboarding] && !liberada(p);
  const totalPresentes = participantes.filter((p) => presentes[p.id_onboarding]).length;
  const totalLiberadas = participantes.filter(liberada).length;
  const marcar = (id, presente) => {
    setPresentes((atual) => ({ ...atual, [id]: presente }));
    if (!presente) setLiberadas((atual) => ({ ...atual, [id]: false }));
  };
  const salvar = async () => {
    setSalvando(true);
    setErro('');
    try {
      const resposta = await salvarChamadaModulo(modulo.id_item, {
        id_onboarding_ref: idOnboarding,
        data_modulo: data,
        participantes: participantes.map((p) => ({
          id_onboarding: p.id_onboarding,
          presente: !!presentes[p.id_onboarding],
          liberar_prova: !!liberadas[p.id_onboarding],
        })),
      });
      if (resposta?.avisos?.length) setAvisos(resposta.avisos);
      else onSalvar();
    } catch (e) {
      setErro(e?.message || 'Não foi possível salvar a chamada.');
      setSalvando(false);
    }
  };

  return html`
    <div class=${`c-janela c-janela--grande tw-chamada ${corClasse}`} role="dialog" aria-modal="true" aria-label="Chamada do módulo">
      <div class="tw-barra"></div>
      <header class="tw-janela-topo">
        <span class="tw-selo">Módulo ${indice + 1}</span>
        <h2>${modulo.titulo}</h2>
        <label class="tw-inline">Dado em <input class="c-entrada c-entrada--compacta" type="date" max=${hoje()} value=${data} onInput=${(e) => setData(e.target.value)} /></label>
      </header>
      <div class="tw-ferramentas">
        <input class="c-entrada c-entrada--compacta tw-cresce" type="search" placeholder="Buscar participante" aria-label="Buscar participante" value=${busca} onInput=${(e) => setBusca(e.target.value)} />
        <span class="c-selo c-selo--sucesso">${totalPresentes} presentes</span>
        ${temProva ? html`<span class="c-selo c-selo--informacao">${totalLiberadas} liberados</span>` : null}
      </div>
      <div class="tw-ferramentas">
        <button type="button" class="c-botao c-botao--secundario c-botao--compacto" disabled=${!participantes.length} onClick=${() => setPresentes(Object.fromEntries(participantes.map((p) => [p.id_onboarding, true])))}><span class="c-ic">${IconeSvg('check')}</span> Marcar todos presentes</button>
        ${temProva ? html`<button type="button" class="c-botao c-botao--secundario c-botao--compacto" disabled=${!participantes.some(podeLiberar)} onClick=${() => setLiberadas((atual) => ({ ...atual, ...Object.fromEntries(participantes.filter(podeLiberar).map((p) => [p.id_onboarding, true])) }))}>Liberar prova para todos os presentes</button>` : null}
      </div>
      ${erro ? html`<p class="c-erro tw-aviso" role="alert">${erro}</p>` : null}
      ${avisos.length ? html`
        <div class="tw-aviso" role="alert">
          <strong>Chamada salva. Confira a presença na escala:</strong>
          ${avisos.map((a, i) => html`<p key=${i} class="c-ajuda">${a.nome}: ${a.motivo}</p>`)}
        </div>` : null}
      <div class="tw-rola">
        <table class="c-tabela c-tabela--compacta tw-lista-chamada">
          <thead><tr><th>Nome</th><th>Presença</th>${temProva ? html`<th>Prova</th>` : null}</tr></thead>
          <tbody>
            ${filtrados.map((p) => {
              const id = p.id_onboarding;
              return html`
              <tr key=${id}>
                <td>${p.nome}</td>
                <td><div class="tw-seg" role="group" aria-label=${`Presença de ${p.nome}`}>
                  <button type="button" aria-pressed=${String(!!presentes[id])} onClick=${() => marcar(id, true)}>Presente</button>
                  <button type="button" aria-pressed=${String(!presentes[id])} disabled=${p.prova_liberada} onClick=${() => marcar(id, false)}>Ausente</button>
                </div></td>
                ${temProva ? html`<td>${liberada(p)
                  ? html`<span class="c-selo c-selo--sucesso">Liberada</span>`
                  : !p.tem_usuario ? html`<span class="c-ajuda">Sem usuário</span>`
                  : html`<button type="button" class="c-botao c-botao--secundario c-botao--compacto" disabled=${!presentes[id]} onClick=${() => setLiberadas((atual) => ({ ...atual, [id]: true }))}>Liberar</button>`}</td>` : null}
              </tr>`;
            })}
          </tbody>
        </table>
      </div>
      <footer class="c-janela-rodape">
        ${avisos.length ? html`<button type="button" class="c-botao c-botao--principal" onClick=${onSalvar}>Fechar</button>` : html`
          <button type="button" class="c-botao c-botao--texto" onClick=${onVoltar}>Voltar</button>
          <button type="button" class="c-botao c-botao--principal" disabled=${salvando || !participantes.length || !data} onClick=${salvar}>${salvando ? 'Salvando...' : 'Salvar chamada'}</button>`}
      </footer>
    </div>`;
}

// PDF e imagem abrem sozinhos; o tipo vem da extensão permitida, nunca do conteúdo.
function ArquivoNaTela({ anexo, onBaixar, onErro }) {
  const [url, setUrl] = useState('');
  const tipo = tipoNaTela(anexo);
  useEffect(() => {
    let criada = '';
    let ativo = true;
    onBaixar(anexo.id_anexo)
      .then((arquivo) => {
        if (!ativo) return;
        criada = URL.createObjectURL(new Blob([arquivo.blob], { type: tipo }));
        setUrl(criada);
      })
      .catch(() => ativo && onErro('Não foi possível abrir o arquivo.'));
    return () => {
      ativo = false;
      if (criada) URL.revokeObjectURL(criada);
    };
  }, [anexo.id_anexo]);
  if (!url) return html`<p class="c-ajuda tw-texto">Abrindo o arquivo...</p>`;
  return tipo === 'application/pdf'
    ? html`<iframe class="tw-arquivo" src=${`${url}#toolbar=0&navpanes=0&view=FitV`} title=${anexo.nome_arquivo_original}></iframe>`
    : html`<img class="tw-arquivo" src=${url} alt=${anexo.nome_arquivo_original} />`;
}

// Chamada fora da apresentação (lista de atribuições): reabre presença e liberação, inclusive depois de encerrado.
export function ChamadaAvulsa({ idTrilha, idOnboarding, onSalvar, onFechar }) {
  const [modulos, setModulos] = useState(null);
  const [ativo, setAtivo] = useState(null);
  const [erro, setErro] = useState('');
  const corClasse = corTreinamento(idTrilha);
  useEffect(() => {
    lerTrilhaOnboarding(idTrilha)
      .then((trilha) => {
        const itens = trilha.itens || [];
        setModulos(itens);
        if (itens.length === 1) setAtivo(0);
      })
      .catch(() => setErro('Não foi possível carregar os módulos do treinamento.'));
  }, [idTrilha]);

  if (ativo !== null) {
    return html`<div class="c-fundo-janela tw-fundo"><${Chamada} corClasse=${corClasse} modulo=${modulos[ativo]} indice=${ativo} idOnboarding=${idOnboarding} onVoltar=${() => (modulos.length > 1 ? setAtivo(null) : onFechar())} onSalvar=${() => { onSalvar(); onFechar(); }} /></div>`;
  }
  return html`<div class="c-fundo-janela tw-fundo">
    <div class=${`c-janela tw-chamada ${corClasse}`} role="dialog" aria-modal="true" aria-label="Escolher módulo">
      <div class="tw-barra"></div>
      <header class="tw-janela-topo">
        <h2>Chamada: escolha o módulo</h2>
        <button type="button" class="c-botao c-botao--texto c-botao--icone c-botao--compacto" aria-label="Fechar" onClick=${onFechar}><span class="c-ic">${IconeSvg('close')}</span></button>
      </header>
      ${erro ? html`<p class="c-erro tw-aviso" role="alert">${erro}</p>` : null}
      <div class="tw-rola">
        ${!modulos && !erro ? html`<p class="c-ajuda tw-aviso">Carregando…</p>` : (modulos || []).map((m, i) => html`
          <div key=${m.id_item} class="tw-documento">
            <span>${i + 1}. ${m.titulo}</span>
            <button type="button" class="c-botao c-botao--secundario c-botao--compacto" onClick=${() => setAtivo(i)}>Abrir chamada</button>
          </div>`)}
      </div>
    </div>
  </div>`;
}

export function ApresentacaoModulo({ idTrilha, nomeTreinamento, trilha, slides, pdfSlideUrl, carregandoSlide, erro, idOnboarding, podeChamada, onChamadaSalva, onBaixar, onAbrirDocumento, onFechar }) {
  const [ativo, setAtivo] = useState(0);
  const [chamada, setChamada] = useState(false);
  const [erroArquivo, setErroArquivo] = useState('');
  const modulos = trilha?.itens || [];
  const modulo = modulos[ativo];
  const anexos = modulo ? (trilha.anexos || []).filter((a) => a.trilha_item_id === modulo.id_item) : [];
  const temConteudo = modulo && (modulo.texto_principal || modulo.descricao || modulo.secoes?.length || modulo.video_nome_original
    || modulo.conteudo_url || modulo.dica_texto || modulo.tabela?.colunas?.length || modulo.saiba_mais?.length);
  const soArquivo = modulo && (modulo.apenas_documento || !temConteudo);
  const naTela = soArquivo ? anexos.find(tipoNaTela) : null;
  const corClasse = corTreinamento(idTrilha);
  const ir = (indice) => { setErroArquivo(''); setAtivo(indice); };

  if (chamada) {
    return html`<div class="c-fundo-janela tw-fundo"><${Chamada} corClasse=${corClasse} modulo=${modulo} indice=${ativo} idOnboarding=${idOnboarding} onVoltar=${() => setChamada(false)} onSalvar=${() => { setChamada(false); onChamadaSalva(); }} /></div>`;
  }

  const documentos = anexos.filter((anexo) => anexo !== naTela).map((anexo) => html`
    <div key=${anexo.id_anexo} class="tw-documento">
      <span>${anexo.nome_arquivo_original}</span>
      <button type="button" class="c-botao c-botao--secundario" onClick=${() => onAbrirDocumento(anexo)}><span class="c-ic">${IconeSvg('download')}</span> Abrir documento</button>
    </div>`);
  const aviso = erro || erroArquivo;

  return html`
    <div class=${`tw-tela ${corClasse}`} role="dialog" aria-modal="true" aria-label="Apresentação do treinamento">
      <div class="tw-barra"></div>
      <header class="tw-janela-topo tw-tela-topo">
        ${modulo ? html`<span class="tw-selo">${ativo + 1} de ${modulos.length}</span>` : null}
        <h2><span class="c-ajuda">${nomeTreinamento}</span> ${modulo?.titulo || ''}</h2>
        <button type="button" class="c-botao c-botao--secundario c-botao--compacto" disabled=${ativo === 0} onClick=${() => ir(ativo - 1)}><span class="c-ic">${IconeSvg('arrow_back')}</span> Anterior</button>
        <button type="button" class="c-botao c-botao--secundario c-botao--compacto" disabled=${ativo >= modulos.length - 1} onClick=${() => ir(ativo + 1)}>Próximo <span class="c-ic">${IconeSvg('arrow_forward')}</span></button>
        <button type="button" class="c-botao c-botao--principal c-botao--compacto" disabled=${!modulo || !podeChamada} title=${podeChamada ? null : 'Seu perfil não lança presença'} onClick=${() => setChamada(true)}>Encerrar módulo</button>
        <button type="button" class="c-botao c-botao--texto c-botao--icone c-botao--compacto" aria-label="Fechar" onClick=${onFechar}><span class="c-ic">${IconeSvg('close')}</span></button>
      </header>
      ${aviso ? html`<p class="c-erro tw-aviso" role="alert">${aviso}</p>` : null}
      ${!modulo ? html`<p class="c-ajuda tw-texto">${aviso ? '' : 'Carregando módulos...'}</p>`
        : naTela ? html`<${ArquivoNaTela} key=${naTela.id_anexo} anexo=${naTela} onBaixar=${onBaixar} onErro=${setErroArquivo} />${documentos}`
          : html`
          <div key=${ativo} class="tw-rola tw-texto tw-leitura">
            ${soArquivo
              ? (anexos.length ? documentos : html`<p class="c-ajuda">Nenhum arquivo neste módulo.</p>`)
              : html`
                ${ativo === 0 && carregandoSlide ? html`<p class="c-ajuda">Carregando o slide enviado...</p>` : null}
                ${ativo === 0 && pdfSlideUrl ? html`<iframe class="tw-slide" src=${pdfSlideUrl} title="Slide do treinamento"></iframe>` : null}
                ${ativo === 0 ? slides.map((slide, i) => html`<div key=${i}><h4>${slide.titulo}</h4><${TextoRico} valor=${slide.texto} /></div>`) : null}
                <${ConteudoModulo} modulo=${modulo} />
                ${documentos}`}
          </div>`}
    </div>`;
}

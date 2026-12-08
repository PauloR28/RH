import { html, useEffect, useState } from '../../infraestrutura-react.js';
import { Esqueleto, Ic, Janela } from '../../ui/components/ds.js?v=20261208-treinamento-provas';
import { definirRetencaoChat, obterRetencaoChat, previaRetencaoChat } from '../../services/api/chat.js?v=20261208-treinamento-provas';

// Prazo de guarda das mensagens (Etapa 7, LGPD). Só o Administrador: o servidor confere perfil + chat.administrar,
// grava na auditoria e pede confirmação (409) quando encurtar o prazo apaga mensagens. Só peças já aprovadas: janela do
// DS, opções como na "Conversa direta" e faixas do DS.

const fmt = new Intl.NumberFormat('pt-BR');
const quando = (iso) => {
  if (!iso) return '';
  const d = new Date(iso);
  return `${d.toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit' })} às ${d.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' })}`;
};
const plural = (n, um, varios) => `${fmt.format(n)} ${n === 1 ? um : varios}`;

export function PrazoGuarda({ inicial = null, aoFechar, aoSalvar }) {
  const [cfg, setCfg] = useState(inicial);
  const [meses, setMeses] = useState(inicial?.retencao_meses || 4);
  const [previa, setPrevia] = useState(null);
  const [entendi, setEntendi] = useState(false);
  const [erro, setErro] = useState('');
  const [salvando, setSalvando] = useState(false);

  useEffect(() => {
    if (inicial) return;
    obterRetencaoChat()
      .then((r) => { setCfg(r); setMeses(r.retencao_meses); })
      .catch((e) => setErro(e?.message || 'Não foi possível carregar o prazo.'));
  }, []);

  // Encurtou o prazo: mostra quantas mensagens saem na próxima madrugada.
  useEffect(() => {
    setEntendi(false);
    setPrevia(null);
    if (!cfg || meses >= cfg.retencao_meses) return;
    previaRetencaoChat(meses).then(setPrevia).catch(() => setPrevia(null));
  }, [meses, cfg?.retencao_meses]);

  const apaga = previa && previa.mensagens > 0;
  const salvar = async (evento) => {
    evento?.preventDefault();
    setSalvando(true);
    setErro('');
    try {
      aoSalvar?.(await definirRetencaoChat(meses, Boolean(apaga && entendi)));
    } catch (e) {
      setErro(e?.message || 'Não foi possível salvar o prazo.');
      setSalvando(false);
    }
  };
  const ultima = cfg?.execucoes?.[0];

  const rodape = html`
    <button type="button" class="c-botao c-botao--secundario" onClick=${aoFechar}>Cancelar</button>
    <button type="submit" form="c-chat-cfg-prazo-form" class="c-botao c-botao--principal"
      disabled=${salvando || !cfg || meses === cfg?.retencao_meses || (apaga && !entendi) || null}>
      <${Ic} nome="check" />${salvando ? 'Salvando…' : 'Salvar'}</button>`;

  return html`<${Janela} titulo="Prazo de guarda" onClose=${aoFechar} rodape=${rodape}>
    <form id="c-chat-cfg-prazo-form" class="c-janela-corpo c-chat-cfg c-chat-cfg-dm c-chat-cfg-prazo" noValidate onSubmit=${salvar}>
      ${!cfg && !erro
        ? html`<${Esqueleto} linhas=${3} />`
        : cfg && html`
            <p class="c-ajuda">Mensagens mais antigas que o prazo são apagadas de vez, toda madrugada, com curtidas, edições e anexos.</p>
            <div class="c-campo" role="radiogroup" aria-labelledby="c-chat-cfg-prazo-rotulo">
              <span class="c-rotulo" id="c-chat-cfg-prazo-rotulo">Guardar as mensagens por</span>
              <div class="c-chat-cfg-dm-opcoes">
                ${cfg.opcoes.map((m) => html`<label key=${m} class="c-marcar">
                  <input type="radio" name="chat-prazo" value=${m} checked=${meses === m} onChange=${() => setMeses(m)} />
                  <span><b>${m} meses${m === cfg.padrao ? ' (padrão)' : ''}</b></span>
                </label>`)}
              </div>
            </div>
            ${apaga
              ? html`<div class="c-faixa c-faixa--atencao" role="alert"><${Ic} nome="warning" /><div class="c-faixa-txt">
                  <p><b>${plural(previa.mensagens, 'mensagem será apagada', 'mensagens serão apagadas')}</b>${previa.anexos
                    ? ` e ${plural(previa.anexos, 'anexo', 'anexos')}` : ''} na próxima madrugada. Isso não volta.</p>
                  <label class="c-marcar"><input type="checkbox" checked=${entendi} onChange=${(e) => setEntendi(e.target.checked)} />
                    <span>Entendi, pode apagar</span></label>
                </div></div>`
              : null}
            <div class="c-faixa c-faixa--informacao" role="note"><${Ic} nome="archive" /><div class="c-faixa-txt">
              <p>Antes de apagar, o texto das conversas vai para o backup. Fotos e arquivos não vão.</p></div></div>
            ${ultima
              ? html`<p class="c-ajuda">${ultima.situacao === 'falha'
                  ? `Última limpeza falhou em ${quando(ultima.executado_em)}. Nada foi perdido; ela tenta de novo na próxima madrugada.`
                  : `Última limpeza: ${quando(ultima.executado_em)} · ${plural(ultima.mensagens, 'mensagem apagada', 'mensagens apagadas')}.`}</p>`
              : null}`}
      ${erro ? html`<div class="c-faixa c-faixa--perigo" role="alert"><${Ic} nome="warning" /><div class="c-faixa-txt"><p>${erro}</p></div></div>` : null}
    </form>
  </${Janela}>`;
}

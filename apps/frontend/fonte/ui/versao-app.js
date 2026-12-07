import { html, useEffect, useState } from '../infraestrutura-react.js?v=20261126-senha';

// Indicador discreto "v AAAA.MM.DD · commit". Lê /versao.json, gerado pelo
// deploy-producao.ps1 a cada deploy. Sem o arquivo (ex.: desenvolvimento), não mostra nada.
let cache = null;

export function VersaoApp({ canto = false }) {
  const [info, setInfo] = useState(cache);
  useEffect(() => {
    if (cache) return undefined;
    let cancelado = false;
    fetch('/versao.json', { cache: 'no-store' })
      .then((r) => (r.ok ? r.json() : null))
      .then((dados) => {
        if (!dados || !dados.versao) return;
        cache = dados;
        if (!cancelado) setInfo(dados);
      })
      .catch(() => {});
    return () => { cancelado = true; };
  }, []);
  if (!info) return null;
  const texto = `v ${info.versao}${info.commit ? ` · ${info.commit}` : ''}`;
  return html`<span class=${canto ? 'c-versao c-versao--canto' : 'c-versao'} title="Versão do sistema" aria-label=${`Versão do sistema ${texto}`}>${texto}</span>`;
}

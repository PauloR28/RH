import { html } from '../../infraestrutura-react.js';
import { resolverAvatarUrl } from '../../shared/avatares.js?v=20261214-abas-escalas';

// Avatar da pessoa no Chat (Etapa 5d, opção B aprovada em 13/12/2026): o avatar ilustrado que ela escolhe em Configurações.
// Sem avatar escolhido (ou código desconhecido), mostra as iniciais como sempre. O servidor só manda o código (avatar-NN).
export function AvatarChat({ avatar = '', iniciais = '' }) {
  const url = resolverAvatarUrl(avatar);
  return url
    ? html`<span class="c-avatar c-avatar--foto" aria-hidden="true"><img src=${url} alt="" loading="lazy" /></span>`
    : html`<span class="c-avatar" aria-hidden="true">${iniciais}</span>`;
}

import { invalidarCacheApi, requisitar, salvarSessaoAutenticacao } from './core.js?v=20261208-treinamento-provas';

const JSON_HEADERS = { 'Content-Type': 'application/json' };

// `token` = token restrito do primeiro acesso: fica só na memória, nunca no armazenamento da sessão.
function chamar(caminho, { metodo = 'GET', corpo, token = '' } = {}) {
  const headers = { ...(corpo ? JSON_HEADERS : {}), ...(token ? { Authorization: `Bearer ${token}` } : {}) };
  return requisitar(
    caminho,
    { method: metodo, headers, ...(corpo ? { body: JSON.stringify(corpo) } : {}) },
    { autenticado: !token },
  );
}

export const lerMeuMfa = () => chamar('/auth/mfa');

export const iniciarMfaApi = (codigo = '', token = '') => chamar('/auth/mfa/setup', { metodo: 'POST', corpo: { code: codigo }, token });

export const ativarMfaApi = (codigo, token = '') => chamar('/auth/mfa/enable', { metodo: 'POST', corpo: { code: codigo }, token });

export const gerarCodigosMfaApi = (codigo) => chamar('/auth/mfa/recovery-codes', { metodo: 'POST', corpo: { code: codigo } });

export async function confirmarMfaMicrosoftApi(codigo) {
  const resultado = await requisitar(
    '/auth/microsoft/mfa',
    { method: 'POST', credentials: 'include', headers: JSON_HEADERS, body: JSON.stringify({ code: codigo }) },
    { autenticado: false },
  );
  salvarSessaoAutenticacao(resultado.access_token, resultado);
  return resultado;
}

export const lerMfaUsuario = (idUsuario) => chamar(`/settings/users/${encodeURIComponent(idUsuario)}/mfa`);

export async function definirExigenciaMfaUsuario(idUsuario, exigencia, justificativa = '') {
  const resultado = await chamar(`/settings/users/${encodeURIComponent(idUsuario)}/mfa/exigencia`, {
    metodo: 'POST', corpo: { exigencia, justificativa },
  });
  invalidarCacheApi('settings:users');
  return resultado;
}

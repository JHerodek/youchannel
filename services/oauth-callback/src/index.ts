/**
 * Serviço de callback OAuth do YouChannel (RN-15).
 *
 * Faz só uma coisa: recebe o código de autorização da rede, troca o código por tokens
 * usando o segredo do app e devolve os tokens ao app em `http://127.0.0.1:<porta>/callback`.
 * Não grava nada (sem KV, D1 ou R2), não guarda código nem token, e não registra em log
 * nada além do que a plataforma já registra (status HTTP e tempo). Nenhum vídeo passa aqui.
 */

export interface Env {
  META_APP_ID: string;
  META_APP_SECRET: string;
  TIKTOK_CLIENT_KEY: string;
  TIKTOK_CLIENT_SECRET: string;
}

export type Provedor = 'meta' | 'tiktok';

type Fetcher = (input: string | URL, init?: RequestInit) => Promise<Response>;

const ENDPOINT_META = 'https://graph.facebook.com/v27.0/oauth/access_token';
const ENDPOINT_TIKTOK = 'https://open.tiktokapis.com/v2/oauth/token/';

/** `state` = `<nonce>.<porta>`: o nonce é gerado pelo app e conferido por ele; a porta aponta o loopback. */
const FORMATO_ESTADO = /^([A-Za-z0-9_-]{16,128})\.(\d{4,5})$/;
const FORMATO_ERRO = /^[a-z0-9_]{1,64}$/i;

/** Tokens devolvidos pela rede; só estes campos seguem para o app. */
const CAMPOS_TOKEN = ['access_token', 'token_type', 'expires_in', 'refresh_token', 'refresh_expires_in', 'open_id', 'scope'] as const;

export class FalhaDeTroca extends Error {}

function resposta(status: number, texto: string): Response {
  return new Response(texto, {
    status,
    headers: { 'Content-Type': 'text/plain; charset=utf-8', 'Cache-Control': 'no-store' },
  });
}

/** Lê e valida o `state`. Sem porta válida não há para onde devolver, então a resposta é 400. */
export function lerEstado(estado: string | null): { nonce: string; porta: number } | null {
  if (estado === null) return null;
  const m = FORMATO_ESTADO.exec(estado);
  if (!m) return null;
  const porta = Number(m[2]);
  if (porta < 1024 || porta > 65535) return null;
  return { nonce: m[1], porta };
}

async function trocaMeta(code: string, redirectUri: string, env: Env, fetcher: Fetcher): Promise<Record<string, string>> {
  const url = new URL(ENDPOINT_META);
  url.searchParams.set('client_id', env.META_APP_ID);
  url.searchParams.set('redirect_uri', redirectUri);
  url.searchParams.set('client_secret', env.META_APP_SECRET);
  url.searchParams.set('code', code);
  const r = await fetcher(url.toString(), { method: 'GET' });
  return extraiTokens(r);
}

async function trocaTikTok(code: string, redirectUri: string, env: Env, fetcher: Fetcher): Promise<Record<string, string>> {
  const corpo = new URLSearchParams({
    client_key: env.TIKTOK_CLIENT_KEY,
    client_secret: env.TIKTOK_CLIENT_SECRET,
    code,
    grant_type: 'authorization_code',
    redirect_uri: redirectUri,
  });
  const r = await fetcher(ENDPOINT_TIKTOK, {
    method: 'POST',
    headers: { 'Content-Type': 'application/x-www-form-urlencoded', 'Cache-Control': 'no-cache' },
    body: corpo.toString(),
  });
  return extraiTokens(r);
}

async function extraiTokens(r: Response): Promise<Record<string, string>> {
  if (!r.ok) throw new FalhaDeTroca('status');
  const json = (await r.json()) as Record<string, unknown>;
  if (typeof json.access_token !== 'string' || json.access_token.length === 0) throw new FalhaDeTroca('sem_token');
  const saida: Record<string, string> = {};
  for (const campo of CAMPOS_TOKEN) {
    const valor = json[campo];
    if (valor !== undefined && valor !== null) saida[campo] = String(valor);
  }
  return saida;
}

function redirecionaParaLoopback(porta: number, parametros: Record<string, string>): Response {
  const destino = new URL(`http://127.0.0.1:${porta}/callback`);
  for (const [chave, valor] of Object.entries(parametros)) destino.searchParams.set(chave, valor);
  return new Response(null, {
    status: 302,
    headers: {
      Location: destino.toString(),
      'Cache-Control': 'no-store',
      'Referrer-Policy': 'no-referrer',
    },
  });
}

/** Trata uma requisição do callback. `fetcher` é injetável para os testes (nenhuma chamada real). */
export async function tratarRequisicao(request: Request, env: Env, fetcher: Fetcher = (i, init) => fetch(i, init)): Promise<Response> {
  if (request.method !== 'GET') return resposta(405, 'Método não permitido');

  const url = new URL(request.url);
  const m = /^\/callback\/(meta|tiktok)$/.exec(url.pathname);
  if (!m) return resposta(404, 'Não encontrado');
  const provedor = m[1] as Provedor;

  const estado = lerEstado(url.searchParams.get('state'));
  if (!estado) return resposta(400, 'Estado inválido');

  const base = { state: url.searchParams.get('state') ?? '', provedor };
  const loopback = (parametros: Record<string, string>) => redirecionaParaLoopback(estado.porta, { ...base, ...parametros });

  const erroDaRede = url.searchParams.get('error');
  if (erroDaRede !== null) {
    return loopback({ erro: FORMATO_ERRO.test(erroDaRede) ? erroDaRede.toLowerCase() : 'erro_desconhecido' });
  }

  const code = url.searchParams.get('code');
  if (!code) return loopback({ erro: 'codigo_ausente' });

  const redirectUri = `${url.origin}/callback/${provedor}`;
  try {
    const tokens = provedor === 'meta'
      ? await trocaMeta(code, redirectUri, env, fetcher)
      : await trocaTikTok(code, redirectUri, env, fetcher);
    return loopback(tokens);
  } catch {
    // Sem detalhe da rede: a resposta de erro não pode vazar corpo, código nem segredo.
    return loopback({ erro: 'troca_falhou' });
  }
}

export default {
  fetch(request: Request, env: Env): Promise<Response> {
    return tratarRequisicao(request, env);
  },
};

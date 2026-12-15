/**
 * Cliente tipado do motor local (EF F2-1-T03, `.claude/rules/api-conventions.md`).
 *
 * Os tipos das rotas vêm de `schema.ts`, gerado pelo `make api` a partir do OpenAPI do
 * motor. Não escreva tipos de resposta à mão: se a API mudar, regenere.
 */
import createClient, { type Client } from 'openapi-fetch'

import type { paths } from './schema'

export type EngineClient = Client<paths>

export interface EngineConnection {
  /** Ex.: `http://127.0.0.1:8765`. O motor só escuta em 127.0.0.1 (RNF-06). */
  baseUrl: string
  /** Token de sessão gerado pelo processo main; vai em toda requisição. */
  token: string
}

export function createEngineClient(
  conexao: EngineConnection,
  fetchImpl?: typeof fetch,
): EngineClient {
  return createClient<paths>({
    baseUrl: conexao.baseUrl,
    headers: { Authorization: `Bearer ${conexao.token}` },
    fetch: fetchImpl,
  })
}

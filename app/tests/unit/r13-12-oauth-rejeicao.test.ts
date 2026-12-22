import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { GoogleOAuth, type FetchLike } from '../../src/main/oauth/google'
import { MetaOAuth } from '../../src/main/oauth/meta'
import { TikTokOAuth, type FetchLikeTikTok } from '../../src/main/oauth/tiktok'
import type { Vault } from '../../src/main/vault/vault'

const CINCO_MINUTOS = 5 * 60_000
const CALLBACK = 'https://oauth.example.workers.dev'
const cofre = {
  get: () => undefined,
  set: () => undefined,
  delete: () => undefined,
} as unknown as Vault

type Abrir = (url: string) => Promise<void>

const provedores: [string, (openExternal: Abrir) => { connect(): Promise<unknown> }][] = [
  [
    'google',
    (openExternal) =>
      new GoogleOAuth({
        clientId: 'client-id-publico',
        vault: cofre,
        openExternal,
        fetch: vi.fn() as unknown as FetchLike,
      }),
  ],
  [
    'meta',
    (openExternal) =>
      new MetaOAuth({ appId: 'app-teste', callbackUrl: CALLBACK, vault: cofre, openExternal }),
  ],
  [
    'tiktok',
    (openExternal) =>
      new TikTokOAuth({
        clientKey: 'chave-teste',
        callbackUrl: CALLBACK,
        vault: cofre,
        openExternal,
        fetch: vi.fn() as unknown as FetchLikeTikTok,
      }),
  ],
]

/** Deixa o fechamento do loopback e a detecção de rejeição órfã do Node acontecerem. */
const girar = async (): Promise<void> => {
  for (let i = 0; i < 5; i += 1) await new Promise((resolve) => setImmediate(resolve))
}

describe('R13-12: falha ao abrir o navegador não deixa rejeição órfã', () => {
  const orfas: unknown[] = []
  const registrar = (motivo: unknown): void => void orfas.push(motivo)

  beforeEach(() => {
    orfas.length = 0
    process.on('unhandledRejection', registrar)
    // Só o setTimeout é falso: o loopback e o setImmediate seguem reais.
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
  })

  afterEach(() => {
    vi.useRealTimers()
    process.off('unhandledRejection', registrar)
  })

  it.each(provedores)(
    'r13_12_%s: connect rejeita com o erro do navegador e limpa o timer',
    async (_nome, criar) => {
      const falha = new Error('sem navegador')
      const oauth = criar(() => Promise.reject(falha))

      await expect(oauth.connect()).rejects.toBe(falha)
      await girar()

      expect(vi.getTimerCount()).toBe(0)
      await vi.advanceTimersByTimeAsync(CINCO_MINUTOS)
      await girar()
      expect(orfas).toEqual([])
    },
  )

  it.each(provedores)(
    'r13_12_%s: retorno recusado antes de o navegador falhar também não fica órfão',
    async (nome, criar) => {
      const falha = new Error('sem navegador')
      const oauth = criar(async (endereco) => {
        const url = new URL(endereco)
        const destino =
          nome === 'google'
            ? `${url.searchParams.get('redirect_uri')}/?error=access_denied`
            : `http://127.0.0.1:${url.searchParams.get('state')!.split('.').pop()}/callback?state=outro`
        await (await fetch(destino, { redirect: 'manual' })).text()
        await girar()
        throw falha
      })

      await expect(oauth.connect()).rejects.toBe(falha)
      await girar()
      expect(orfas).toEqual([])
    },
  )
})

// R15-09: os IDs OAuth públicos são embutidos no build (MAIN_VITE_*), não lidos em runtime.
import { readdirSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import type { ConfigEnv } from 'vite'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import config from '../../electron.vite.config'

const ler = (caminho: string): string =>
  readFileSync(fileURLToPath(new URL(caminho, import.meta.url)), 'utf8')

const IDS = ['GOOGLE_CLIENT_ID', 'META_APP_ID', 'TIKTOK_CLIENT_KEY', 'OAUTH_CALLBACK_URL']

function fontesDoMain(): string[] {
  const raiz = new URL('../../src/main/', import.meta.url)
  return readdirSync(fileURLToPath(raiz), { recursive: true, encoding: 'utf8' })
    .filter((arquivo) => arquivo.endsWith('.ts'))
    .map((arquivo) => readFileSync(fileURLToPath(new URL(arquivo, raiz)), 'utf8'))
}

/** Avalia a configuração do electron-vite como o `electron-vite build` faz. */
async function construir(): Promise<unknown> {
  const env: ConfigEnv = { command: 'build', mode: 'production' }
  const resolver = config as unknown as (env: ConfigEnv) => unknown
  expect(typeof resolver).toBe('function')
  return resolver(env)
}

beforeEach(() => {
  for (const id of IDS) vi.stubEnv(`MAIN_VITE_${id}`, '')
  vi.stubEnv('YOUCHANNEL_REQUIRE_OAUTH_IDS', '')
})

afterEach(() => {
  vi.unstubAllEnvs()
  vi.restoreAllMocks()
})

describe('R15-09: IDs OAuth públicos no build de produção', () => {
  it('o processo main não lê os IDs públicos de process.env', () => {
    const leitura = new RegExp(`process\\.env(\\.|\\[['"])\\w*(${IDS.join('|')})`)
    expect(fontesDoMain().filter((fonte) => leitura.test(fonte))).toHaveLength(0)
  })

  it('o main recebe os valores de import.meta.env.MAIN_VITE_*', async () => {
    for (const id of IDS) vi.stubEnv(`MAIN_VITE_${id}`, `valor-${id}`)
    const { idsOAuth } = await import('../../src/main/oauth/ids')
    expect(idsOAuth()).toEqual({
      googleClientId: 'valor-GOOGLE_CLIENT_ID',
      metaAppId: 'valor-META_APP_ID',
      tiktokClientKey: 'valor-TIKTOK_CLIENT_KEY',
      callbackUrl: 'valor-OAUTH_CALLBACK_URL',
    })
  })

  it('com a marca de release e um ID vazio, o build falha e diz qual', async () => {
    for (const id of IDS) vi.stubEnv(`MAIN_VITE_${id}`, 'preenchido')
    vi.stubEnv('MAIN_VITE_META_APP_ID', '  ')
    vi.stubEnv('YOUCHANNEL_REQUIRE_OAUTH_IDS', '1')
    await expect(construir()).rejects.toThrow('MAIN_VITE_META_APP_ID')
  })

  it('com a marca e todos os IDs preenchidos, o build segue sem aviso', async () => {
    for (const id of IDS) vi.stubEnv(`MAIN_VITE_${id}`, 'preenchido')
    vi.stubEnv('YOUCHANNEL_REQUIRE_OAUTH_IDS', '1')
    const aviso = vi.spyOn(console, 'warn').mockImplementation(() => {})
    await expect(construir()).resolves.toBeDefined()
    expect(aviso).not.toHaveBeenCalled()
  })

  it('sem a marca, ID vazio só gera aviso', async () => {
    const aviso = vi.spyOn(console, 'warn').mockImplementation(() => {})
    await expect(construir()).resolves.toBeDefined()
    for (const id of IDS) {
      expect(aviso).toHaveBeenCalledWith(expect.stringContaining(`MAIN_VITE_${id}`))
    }
  })

  it('o release.yml define os IDs como padrão e não liga a checagem (decisão de 2026-12-24)', () => {
    const release = ler('../../../.github/workflows/release.yml')
    const passo = release.split(/\n {6}- /).find((trecho) => trecho.includes('run: make build'))
    for (const id of IDS) expect(passo).toContain(`MAIN_VITE_${id}: \${{ vars.${id} }}`)
    expect(passo).not.toContain('YOUCHANNEL_REQUIRE_OAUTH_IDS')
    expect(ler('../../../.github/workflows/ci.yml')).not.toContain('YOUCHANNEL_REQUIRE_OAUTH_IDS')
  })
})

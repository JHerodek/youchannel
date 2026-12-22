import { mkdtempSync, readdirSync, readFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import {
  GoogleOAuth,
  OAuthError,
  YOUTUBE_UPLOAD_SCOPE,
  type FetchLike,
} from '../../src/main/oauth/google'
import { criarPkce } from '../../src/main/oauth/pkce'
import { redigir } from '../../src/main/logging/redact'
import { type SafeStorageLike, Vault, VaultUnavailableError } from '../../src/main/vault/vault'
import { createHash } from 'node:crypto'

const ACCESS = 'ya29.access-token-secreto'
const REFRESH = '1//refresh-token-secreto'

// Cofre falso: "cifra" invertendo os bytes, o suficiente para provar que o claro não é gravado.
const storageFalso = (disponivel = true): SafeStorageLike => ({
  isEncryptionAvailable: () => disponivel,
  encryptString: (t) => Buffer.from(Buffer.from(t).reverse()),
  decryptString: (b) => Buffer.from(b).reverse().toString(),
})

function ambiente(opcoes: { retorno?: 'ok' | 'negado' | 'estado' } = {}) {
  const pasta = mkdtempSync(join(tmpdir(), 'yc-vault-'))
  const vault = new Vault(storageFalso(), join(pasta, 'vault.bin'))
  let agora = 1_000_000
  const chamadas: { url: string; body: URLSearchParams }[] = []
  const fetch: FetchLike = async (url, init) => {
    const body = new URLSearchParams(init.body)
    chamadas.push({ url, body })
    if (url.endsWith('/revoke')) return { ok: true, status: 200, json: async () => ({}) }
    const renovacao = body.get('grant_type') === 'refresh_token'
    return {
      ok: true,
      status: 200,
      json: async () => ({
        access_token: renovacao ? 'ya29.renovado' : ACCESS,
        ...(renovacao ? {} : { refresh_token: REFRESH }),
        expires_in: 3600,
        scope: YOUTUBE_UPLOAD_SCOPE,
      }),
    }
  }
  const aberturas: URL[] = []
  // O "navegador" abre a URL de consentimento e devolve o código ao loopback.
  const openExternal = async (u: string) => {
    const url = new URL(u)
    aberturas.push(url)
    const retorno = new URL(url.searchParams.get('redirect_uri') as string)
    if (opcoes.retorno === 'negado') retorno.searchParams.set('error', 'access_denied')
    else retorno.searchParams.set('code', 'codigo-simulado')
    retorno.searchParams.set(
      'state',
      opcoes.retorno === 'estado' ? 'outro' : (url.searchParams.get('state') as string),
    )
    void globalThis.fetch(retorno)
  }
  const oauth = new GoogleOAuth({
    clientId: 'client-id-publico',
    vault,
    openExternal,
    fetch,
    now: () => agora,
    timeoutMs: 2000,
  })
  return { oauth, vault, pasta, chamadas, aberturas, avancar: (ms: number) => (agora += ms) }
}

describe('PKCE', () => {
  it('o challenge é o SHA-256 em Base64URL do verifier', () => {
    const { verifier, challenge } = criarPkce()
    expect(challenge).toBe(createHash('sha256').update(verifier).digest('base64url'))
    expect(verifier.length).toBeGreaterThanOrEqual(43)
  })
})

describe('Google OAuth (RF-07)', () => {
  let amb: ReturnType<typeof ambiente>
  beforeEach(() => {
    amb = ambiente()
  })

  it('rf07_conectar_youtube: loopback com PKCE, troca o código e guarda no cofre', async () => {
    expect(amb.oauth.status()).toEqual({ connected: false })
    const conta = await amb.oauth.connect()

    expect(conta).toEqual({ connected: true, scope: YOUTUBE_UPLOAD_SCOPE })
    const auth = amb.aberturas[0]!
    expect(auth.searchParams.get('code_challenge_method')).toBe('S256')
    expect(auth.searchParams.get('redirect_uri')).toMatch(/^http:\/\/127\.0\.0\.1:\d+$/)
    expect(auth.searchParams.get('scope')).toBe(
      `${YOUTUBE_UPLOAD_SCOPE} https://www.googleapis.com/auth/youtube.force-ssl https://www.googleapis.com/auth/yt-analytics.readonly`,
    )
    const troca = amb.chamadas[0]!.body
    expect(troca.get('code')).toBe('codigo-simulado')
    expect(troca.get('client_secret')).toBeNull()
    // O verifier enviado na troca bate com o challenge da URL de consentimento.
    expect(createHash('sha256').update(troca.get('code_verifier')!).digest('base64url')).toBe(
      auth.searchParams.get('code_challenge'),
    )
  })

  it('rn08_token_fora_do_sqlite_e_logs: nada em claro em arquivo e redigido em log', async () => {
    await amb.oauth.connect()
    for (const nome of readdirSync(amb.pasta)) {
      const conteudo = readFileSync(join(amb.pasta, nome)).toString('latin1')
      expect(conteudo).not.toContain(ACCESS)
      expect(conteudo).not.toContain(REFRESH)
    }
    expect(redigir(`Authorization: Bearer ${ACCESS}`)).not.toContain(ACCESS)
    expect(redigir(`refresh_token=${REFRESH}`)).not.toContain(REFRESH)
  })

  it('renova o access token perto de expirar e mantém o refresh_token', async () => {
    await amb.oauth.connect()
    expect(await amb.oauth.getAccessToken()).toBe(ACCESS)
    amb.avancar(3_600_000)
    expect(await amb.oauth.getAccessToken()).toBe('ya29.renovado')
    expect(amb.chamadas.at(-1)!.body.get('refresh_token')).toBe(REFRESH)
    expect(await amb.oauth.getAccessToken()).toBe('ya29.renovado')
  })

  it('desconectar revoga e apaga do cofre', async () => {
    await amb.oauth.connect()
    await amb.oauth.disconnect()
    expect(amb.oauth.status()).toEqual({ connected: false })
    expect(amb.chamadas.at(-1)!.url).toMatch(/revoke$/)
    await expect(amb.oauth.getAccessToken()).rejects.toMatchObject({ codigo: 'sem_conta' })
    await amb.oauth.disconnect()
  })

  it('consentimento negado e estado inválido viram erro tipado', async () => {
    await expect(ambiente({ retorno: 'negado' }).oauth.connect()).rejects.toMatchObject({
      codigo: 'negado',
    })
    await expect(ambiente({ retorno: 'estado' }).oauth.connect()).rejects.toBeInstanceOf(OAuthError)
  })

  it('falha na troca de tokens não grava nada', async () => {
    const { vault } = amb
    const falha: FetchLike = async () => ({ ok: false, status: 400, json: async () => ({}) })
    const oauth = new GoogleOAuth({
      clientId: 'x',
      vault,
      fetch: falha,
      openExternal: async (u) => {
        const url = new URL(u)
        const r = new URL(url.searchParams.get('redirect_uri')!)
        r.searchParams.set('code', 'c')
        r.searchParams.set('state', url.searchParams.get('state')!)
        void globalThis.fetch(r)
      },
    })
    await expect(oauth.connect()).rejects.toMatchObject({ codigo: 'troca_falhou' })
    expect(oauth.status().connected).toBe(false)
  })

  it('esgota o tempo sem consentimento', async () => {
    const oauth = new GoogleOAuth({
      clientId: 'x',
      vault: amb.vault,
      fetch: vi.fn(),
      openExternal: () => undefined,
      timeoutMs: 20,
    })
    await expect(oauth.connect()).rejects.toMatchObject({ codigo: 'tempo_esgotado' })
  })
})

describe('Cofre', () => {
  it('cifra, apaga e falha claramente sem o cofre do sistema', () => {
    const pasta = mkdtempSync(join(tmpdir(), 'yc-vault-'))
    const vault = new Vault(storageFalso(), join(pasta, 'v.bin'))
    vault.set('a', 'segredo')
    expect(vault.get('a')).toBe('segredo')
    vault.delete('a')
    vault.delete('inexistente')
    expect(vault.get('a')).toBeUndefined()
    const sem = new Vault(storageFalso(false), join(pasta, 'w.bin'))
    expect(() => sem.set('a', 'x')).toThrow(VaultUnavailableError)
  })
})

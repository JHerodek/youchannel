import { describe, expect, it } from 'vitest'
import { GoogleOAuth } from '../../src/main/oauth/google'
import type { Vault } from '../../src/main/vault/vault'

const PREFIXO = 'https://www.googleapis.com/auth/'

async function escoposDaUrlDeAutorizacao(): Promise<string[]> {
  let url: URL | undefined
  const oauth = new GoogleOAuth({
    clientId: 'client-id-publico',
    vault: {} as Vault,
    openExternal: (u) => {
      url = new URL(u)
    },
    fetch: async () => ({ ok: false, status: 500, json: async () => ({}) }),
    timeoutMs: 50,
  })
  await expect(oauth.connect()).rejects.toMatchObject({ codigo: 'tempo_esgotado' })
  return (url?.searchParams.get('scope') ?? '').split(' ')
}

describe('R16-02: escopo do YouTube Analytics (RF-26, RF-28)', () => {
  it('r16-02-url pede yt-analytics.readonly sem remover os escopos atuais', async () => {
    expect(await escoposDaUrlDeAutorizacao()).toEqual(
      expect.arrayContaining([
        `${PREFIXO}youtube.upload`,
        `${PREFIXO}youtube.force-ssl`,
        `${PREFIXO}yt-analytics.readonly`,
      ]),
    )
  })
})

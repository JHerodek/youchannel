// @vitest-environment node
// R16-01: sem `pages_show_list`, `/me/accounts` não devolve as páginas e a conta profissional do
// Instagram não é achada (RF-07, RF-09, RF-32).
import { describe, expect, it } from 'vitest'
import { MetaOAuth } from '../../src/main/oauth/meta'
import type { Vault } from '../../src/main/vault/vault'

describe('URL de autorização da Meta (R16-01)', () => {
  it('rf07_pede_pages_show_list_junto_dos_escopos_anteriores', async () => {
    let urlAberta = ''
    const oauth = new MetaOAuth({
      appId: 'app-teste',
      callbackUrl: 'https://oauth.example.workers.dev',
      vault: { get: () => undefined } as unknown as Vault,
      openExternal: (url) => {
        urlAberta = url
        throw new Error('navegador não abre no teste')
      },
    })

    await expect(oauth.connect()).rejects.toThrow('navegador não abre no teste')

    const escopos = new URL(urlAberta).searchParams.get('scope')?.split(',')
    expect(escopos).toEqual(
      expect.arrayContaining([
        'instagram_basic',
        'instagram_content_publish',
        'instagram_manage_comments',
        'pages_read_engagement',
        'pages_show_list',
      ]),
    )
  })
})

import { afterEach, describe, expect, it } from 'vitest'
import { mensagemDoAviso } from '../../src/main/notifications/avisos'
import { GoogleOAuth } from '../../src/main/oauth/google'
import { TEXTOS_MAIN } from '../../src/main/textos'
import type { VaultLike } from '../../src/main/vault/vault'

const textos = TEXTOS_MAIN as unknown as { oauth?: { paginaRetorno: string } }
const original = textos.oauth?.paginaRetorno

describe('R12-7: textos do processo main', () => {
  afterEach(() => {
    if (textos.oauth && original !== undefined) textos.oauth.paginaRetorno = original
  })

  it('r12-7-aviso-sem-id-interno: item sem nome aparece com rótulo legível, não o ID', () => {
    const { body } = mensagemDoAviso({
      tipo: 'concluida',
      publicacaoId: 4821,
      itemName: '',
      network: 'youtube',
    })

    expect(body).not.toContain('4821')
    expect(body).toBe('Um vídeo foi publicado no YouTube.')
  })

  it('r12-7-pagina-oauth-central: a resposta do retorno vem da constante central', async () => {
    expect(original).toBe('Pode fechar esta aba e voltar ao YouChannel.')
    textos.oauth!.paginaRetorno = 'texto trocado pelo teste'
    let pagina: Promise<string> | undefined
    const vault: VaultLike = { get: () => undefined, set: () => {}, delete: () => {} }
    const oauth = new GoogleOAuth({
      clientId: 'client-id-publico',
      vault,
      openExternal: (u) => {
        const url = new URL(u)
        const retorno = new URL(url.searchParams.get('redirect_uri')!)
        retorno.searchParams.set('error', 'access_denied')
        retorno.searchParams.set('state', url.searchParams.get('state')!)
        pagina = globalThis.fetch(retorno).then((r) => r.text())
      },
      fetch: async () => ({ ok: true, status: 200, json: async () => ({}) }),
      timeoutMs: 2000,
    })

    await expect(oauth.connect()).rejects.toMatchObject({ codigo: 'negado' })
    expect(await pagina).toBe('texto trocado pelo teste')
  })
})

import { createServer } from 'node:http'
import { afterEach, describe, expect, it } from 'vitest'
import { esperarRetornoDoWorker, ouvir } from '../../src/main/oauth/callbackWorker'
import { TEXTOS_MAIN } from '../../src/main/textos'

const textos = TEXTOS_MAIN as unknown as { oauth: { paginaRetorno: string } }
const original = textos.oauth.paginaRetorno

describe('R12-16: página de retorno do serviço de callback', () => {
  afterEach(() => {
    textos.oauth.paginaRetorno = original
  })

  it('r12-16-pagina-retorno-central: a resposta do retorno vem da constante central', async () => {
    textos.oauth.paginaRetorno = 'texto trocado pelo teste'
    const servidor = createServer()
    const porta = await ouvir(servidor)
    const retorno = esperarRetornoDoWorker(
      servidor,
      'nonce',
      2000,
      500,
      (mensagem) => new Error(mensagem),
    )

    const resposta = await globalThis.fetch(
      `http://127.0.0.1:${porta}/callback?state=nonce.${porta}`,
    )

    expect(await resposta.text()).toBe('texto trocado pelo teste')
    await expect(retorno).resolves.toMatchObject({ state: `nonce.${porta}` })
  })
})

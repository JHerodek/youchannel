import { describe, expect, it } from 'vitest'
import { mesclaIds, type IdsOAuth } from '../../src/main/oauth/ids'
import { validaMudancasDeConfiguracao } from '../../src/shared/ipc'

const DO_BUILD: IdsOAuth = {
  googleClientId: 'google-do-build',
  metaAppId: 'meta-do-build',
  tiktokClientKey: 'tiktok-do-build',
  callbackUrl: 'https://build.exemplo.dev/cb',
}

describe('FP-T03: IDs OAuth digitados na tela', () => {
  it('o valor digitado sobrescreve o do build', () => {
    const resultado = mesclaIds(DO_BUILD, {
      oauth_google_client_id: '  google-da-tela ',
      oauth_callback_url: 'https://tela.exemplo.dev/cb',
    })
    expect(resultado.googleClientId).toBe('google-da-tela')
    expect(resultado.callbackUrl).toBe('https://tela.exemplo.dev/cb')
    expect(resultado.metaAppId).toBe('meta-do-build')
  })

  it('vazio ou ausente mantém o valor do build', () => {
    const resultado = mesclaIds(DO_BUILD, {
      oauth_meta_app_id: '   ',
      oauth_tiktok_client_key: undefined,
    })
    expect(resultado).toEqual(DO_BUILD)
  })

  it('não altera o objeto do build', () => {
    mesclaIds(DO_BUILD, { oauth_google_client_id: 'x' })
    expect(DO_BUILD.googleClientId).toBe('google-do-build')
  })
})

describe('FP-T03: IPC aceita as quatro chaves da tela', () => {
  it('aceita texto nas chaves dos IDs e recusa chave fora da lista', () => {
    expect(
      validaMudancasDeConfiguracao([
        { oauth_google_client_id: 'abc', oauth_callback_url: 'https://x.dev/cb' },
      ]),
    ).toEqual({ oauth_google_client_id: 'abc', oauth_callback_url: 'https://x.dev/cb' })
    expect(() => validaMudancasDeConfiguracao([{ oauth_outra: 'x' }])).toThrow('desconhecida')
  })
})

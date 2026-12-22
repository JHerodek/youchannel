import { describe, expect, it } from 'vitest'
import { MetaOAuth, MetaOAuthError, VAULT_KEY_META } from '../../src/main/oauth/meta'
import type { Vault } from '../../src/main/vault/vault'

/** Cofre em memória com a mesma forma usada pelo OAuth. */
function cofreEmMemoria() {
  const dados = new Map<string, string>()
  return {
    dados,
    get: (chave: string) => dados.get(chave),
    set: (chave: string, valor: string) => void dados.set(chave, valor),
    delete: (chave: string) => void dados.delete(chave),
  }
}

/**
 * Simula o retorno do Worker: abre o `state` (nonce.porta) que o app mandou à Meta e faz a
 * requisição que o navegador faria ao 127.0.0.1. Nenhuma chamada à rede externa.
 */
function workerSimulado(parametros: (state: string) => Record<string, string>) {
  return async (url: string): Promise<void> => {
    const state = new URL(url).searchParams.get('state') ?? ''
    const porta = state.split('.').pop()
    const destino = new URL(`http://127.0.0.1:${porta}/callback`)
    for (const [k, v] of Object.entries(parametros(state))) destino.searchParams.set(k, v)
    // Dispara sem esperar: o connect() aguarda o retorno.
    void fetch(destino, { redirect: 'manual' }).catch(() => undefined)
  }
}

describe('OAuth da Meta pelo callback (RF-07, RN-15)', () => {
  it('rf07_meta_guarda_tokens_no_cofre_e_responde_302_sem_parametros', async () => {
    const cofre = cofreEmMemoria()
    let respostaFinal: Response | undefined
    const oauth = new MetaOAuth({
      appId: 'app-teste',
      callbackUrl: 'https://oauth.example.workers.dev',
      vault: cofre as unknown as Vault,
      pausaFinalMs: 0,
      openExternal: async (url) => {
        const state = new URL(url).searchParams.get('state') ?? ''
        const porta = state.split('.').pop()
        const destino = new URL(`http://127.0.0.1:${porta}/callback`)
        destino.search = new URLSearchParams({
          state,
          provedor: 'meta',
          access_token: 'EAAB-token-de-teste',
          token_type: 'bearer',
          expires_in: '5000',
        }).toString()
        respostaFinal = await fetch(destino, { redirect: 'manual' })
      },
    })

    expect(await oauth.connect()).toEqual({ connected: true })
    expect(respostaFinal?.status).toBe(302)
    expect(respostaFinal?.headers.get('location')).toBe('/concluido')
    expect(cofre.dados.get(VAULT_KEY_META)).toContain('EAAB-token-de-teste')
    const guardado = JSON.parse(cofre.dados.get(VAULT_KEY_META) ?? '{}') as { expiresAt?: number }
    expect(typeof guardado.expiresAt).toBe('number')
    expect(guardado.expiresAt).toBeGreaterThan(Date.now() + 4_000_000)
    expect(await oauth.getAccessToken()).toBe('EAAB-token-de-teste')
  })

  it('rf07_meta_retorno_so_vale_uma_vez: segunda chamada ao callback recebe 404', async () => {
    const cofre = cofreEmMemoria()
    const segunda: number[] = []
    const oauth = new MetaOAuth({
      appId: 'app-teste',
      callbackUrl: 'https://oauth.example.workers.dev',
      vault: cofre as unknown as Vault,
      pausaFinalMs: 200,
      openExternal: async (url) => {
        const state = new URL(url).searchParams.get('state') ?? ''
        const porta = state.split('.').pop()
        const destino = `http://127.0.0.1:${porta}/callback?state=${encodeURIComponent(state)}&access_token=t1`
        await fetch(destino, { redirect: 'manual' })
        segunda.push((await fetch(destino, { redirect: 'manual' })).status)
      },
    })
    await oauth.connect()
    expect(segunda).toEqual([404])
  })

  it('rf07_meta_estado_com_nonce_errado_e_rejeitado', async () => {
    const oauth = new MetaOAuth({
      appId: 'app-teste',
      callbackUrl: 'https://oauth.example.workers.dev',
      vault: cofreEmMemoria() as unknown as Vault,
      pausaFinalMs: 0,
      openExternal: workerSimulado(() => ({
        state: 'outro-nonce-qualquer.00000',
        access_token: 'x',
      })),
    })
    await expect(oauth.connect()).rejects.toMatchObject({ codigo: 'estado_invalido' })
  })

  it('rf07_meta_consentimento_negado_vira_erro_negado', async () => {
    const oauth = new MetaOAuth({
      appId: 'app-teste',
      callbackUrl: 'https://oauth.example.workers.dev',
      vault: cofreEmMemoria() as unknown as Vault,
      pausaFinalMs: 0,
      openExternal: workerSimulado((state) => ({ state, erro: 'access_denied' })),
    })
    await expect(oauth.connect()).rejects.toBeInstanceOf(MetaOAuthError)
    await expect(oauth.connect()).rejects.toMatchObject({ codigo: 'negado' })
  })

  it('rf07_meta_sem_retorno_no_prazo_vira_tempo_esgotado', async () => {
    const oauth = new MetaOAuth({
      appId: 'app-teste',
      callbackUrl: 'https://oauth.example.workers.dev',
      vault: cofreEmMemoria() as unknown as Vault,
      timeoutMs: 50,
      openExternal: async () => undefined,
    })
    await expect(oauth.connect()).rejects.toMatchObject({ codigo: 'tempo_esgotado' })
  })

  it('rf07_meta_sem_conta_ou_com_token_vencido_nao_entrega_token', async () => {
    const cofre = cofreEmMemoria()
    const oauth = new MetaOAuth({
      appId: 'app-teste',
      callbackUrl: 'https://oauth.example.workers.dev',
      vault: cofre as unknown as Vault,
      now: () => 1_000,
      openExternal: async () => undefined,
    })
    await expect(oauth.getAccessToken()).rejects.toMatchObject({ codigo: 'sem_conta' })
    cofre.set(VAULT_KEY_META, JSON.stringify({ accessToken: 'velho', expiresAt: 500 }))
    await expect(oauth.getAccessToken()).rejects.toMatchObject({ codigo: 'expirado' })
  })

  it('rf07_meta_desconectar_apaga_o_token_do_cofre', async () => {
    const cofre = cofreEmMemoria()
    cofre.set(VAULT_KEY_META, JSON.stringify({ accessToken: 'sensivel' }))
    const oauth = new MetaOAuth({
      appId: 'app-teste',
      callbackUrl: 'https://oauth.example.workers.dev',
      vault: cofre as unknown as Vault,
      openExternal: async () => undefined,
    })
    await oauth.disconnect()
    expect(oauth.status()).toEqual({ connected: false })
    expect(cofre.dados.has(VAULT_KEY_META)).toBe(false)
  })

  it('rn15_meta_longa_duracao_guarda_token_longo_e_validade_no_cofre_e_pede_reconexao', async () => {
    // Resposta gravada do Worker: token de longa duração (~60 dias) com expires_in.
    const VALIDADE_S = 5184000
    const cofre = cofreEmMemoria()
    let agora = 1_000_000
    const oauth = new MetaOAuth({
      appId: 'app-teste',
      callbackUrl: 'https://oauth.example.workers.dev',
      vault: cofre as unknown as Vault,
      pausaFinalMs: 0,
      now: () => agora,
      openExternal: async (url) => {
        const state = new URL(url).searchParams.get('state') ?? ''
        const porta = state.split('.').pop()
        const destino = new URL(`http://127.0.0.1:${porta}/callback`)
        destino.search = new URLSearchParams({
          state,
          provedor: 'meta',
          access_token: 'EAAB-token-longo',
          token_type: 'bearer',
          expires_in: String(VALIDADE_S),
        }).toString()
        await fetch(destino, { redirect: 'manual' })
      },
    })

    await oauth.connect()
    const guardado = JSON.parse(cofre.dados.get(VAULT_KEY_META) ?? '{}')
    expect(guardado.accessToken).toBe('EAAB-token-longo')
    expect(guardado.expiresAt).toBe(agora + VALIDADE_S * 1000)
    expect(await oauth.getAccessToken()).toBe('EAAB-token-longo')

    // Vencido o prazo, o app não entrega token e pede reconexão (erro 'expirado').
    agora = guardado.expiresAt
    await expect(oauth.getAccessToken()).rejects.toMatchObject({ codigo: 'expirado' })
  })
})

// @vitest-environment node
// R17-03: token recusado pela rede (401) força a renovação antes de ser reenviado ao motor.
import { describe, expect, it, vi } from 'vitest'
import { EntregadorDeTokens } from '../../src/main/conta/entregaDeTokens'
import { TokensPorConta } from '../../src/main/conta/tokensPorConta'
import { EngineHttp } from '../../src/main/engine/http'
import { GoogleOAuth } from '../../src/main/oauth/google'
import { TikTokOAuth } from '../../src/main/oauth/tiktok'
import type { VaultLike } from '../../src/main/vault/vault'

const AGORA = Date.UTC(2026, 11, 22, 12, 0, 0)
const CONTA = {
  id: 1,
  network: 'youtube',
  displayName: 'Canal',
  externalId: 'UC1',
  state: 'conectada',
}

function cofre(chave: string, tokens: Record<string, unknown>): VaultLike {
  const guardado = new Map([[chave, JSON.stringify(tokens)]])
  return {
    get: (k) => guardado.get(k),
    set: (k, v) => void guardado.set(k, v),
    delete: (k) => void guardado.delete(k),
  }
}

/** Google com um token que o cofre ainda dá como válido por 1 h. */
function google(resposta: { ok: boolean; status: number; corpo: unknown }) {
  const fetch = vi.fn().mockResolvedValue({
    ok: resposta.ok,
    status: resposta.status,
    json: async () => resposta.corpo,
  })
  return new GoogleOAuth({
    clientId: 'c',
    vault: cofre('oauth.google', {
      accessToken: 'recusado',
      refreshToken: 'r',
      expiresAt: AGORA + 3_600_000,
      scope: 's',
    }),
    openExternal: vi.fn(),
    fetch,
    now: () => AGORA,
  })
}

function entregador(oauth: { getAccessToken(forcar?: boolean): Promise<string> }, conta = CONTA) {
  const motor = {
    listarContas: vi.fn().mockResolvedValue([{ ...conta, tokenRecusado: true }]),
    definirTokenDaConta: vi.fn().mockResolvedValue(undefined),
    marcarContaRequerAcao: vi.fn().mockResolvedValue(undefined),
  }
  const porConta = new TokensPorConta({
    cofre: () => undefined,
    redes: {
      youtube: {
        chaveDoCofre: 'oauth.google',
        criar: () => ({
          getAccessToken: (forcar?: boolean) => oauth.getAccessToken(forcar),
          disconnect: async () => {},
        }),
      },
    },
  })
  const servico = new EntregadorDeTokens({
    motor: () => motor,
    fontes: { youtube: porConta },
    registrar: vi.fn(),
    agora: () => AGORA,
  })
  return { motor, servico }
}

describe('R17-03 token recusado', () => {
  it('test_r17_03_token_recusado_forca_a_renovacao', async () => {
    const { motor, servico } = entregador(
      google({ ok: true, status: 200, corpo: { access_token: 'novo', expires_in: 3600 } }),
    )
    await servico.ciclo()
    expect(motor.definirTokenDaConta).toHaveBeenCalledWith(1, 'novo', expect.any(String), true)
  })

  it('test_r17_03_invalid_grant_na_renovacao_forcada_vira_requer_acao', async () => {
    const { motor, servico } = entregador(
      google({ ok: false, status: 400, corpo: { error: 'invalid_grant' } }),
    )
    await servico.ciclo()
    expect(motor.marcarContaRequerAcao).toHaveBeenCalledWith(1)
    expect(motor.definirTokenDaConta).not.toHaveBeenCalled()
  })

  it('test_r17_03_falha_temporaria_nao_reenvia_o_token_recusado', async () => {
    const { motor, servico } = entregador(google({ ok: false, status: 503, corpo: {} }))
    await servico.ciclo()
    expect(motor.definirTokenDaConta).not.toHaveBeenCalled()
    expect(motor.marcarContaRequerAcao).not.toHaveBeenCalled()
  })

  it('test_r17_03_tiktok_renova_mesmo_antes_do_vencimento', async () => {
    const fetch = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({ access_token: 'novo', refresh_token: 'r2', expires_in: 7200 }),
    })
    const oauth = new TikTokOAuth({
      clientKey: 'k',
      callbackUrl: 'https://callback.invalid',
      vault: cofre('oauth.tiktok', {
        accessToken: 'recusado',
        refreshToken: 'r',
        expiresAt: AGORA + 3_600_000,
        refreshExpiresAt: AGORA + 86_400_000,
        openId: 'o',
      }),
      openExternal: vi.fn(),
      fetch,
      now: () => AGORA,
    })
    expect(await oauth.getAccessToken()).toBe('recusado')
    expect(await oauth.getAccessToken(true)).toBe('novo')
  })

  it('test_r17_03_cliente_do_motor_le_o_aviso_e_marca_o_token_renovado', async () => {
    const fetch = vi.fn().mockImplementation(async (_url: string, init: { method: string }) => ({
      ok: true,
      status: init.method === 'PUT' ? 204 : 200,
      json: async () => ({
        items: [
          {
            id: 1,
            network: 'youtube',
            display_name: 'Canal',
            external_id: 'UC1',
            state: 'conectada',
            renovar_acesso: true,
          },
        ],
      }),
    }))
    const motor = new EngineHttp({ baseUrl: 'http://127.0.0.1:9', token: 't', fetch })
    expect((await motor.listarContas())[0].tokenRecusado).toBe(true)
    await motor.definirTokenDaConta(1, 'novo', '2026-12-22T12:00:50.000Z', true)
    expect(JSON.parse(fetch.mock.calls[1][1].body)).toMatchObject({ renovado: true })
  })
})

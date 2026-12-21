// @vitest-environment node
// R5-B5: renovação de token que falha de vez leva a conta a `requer_acao` e avisa na agenda.
import { describe, expect, it, vi } from 'vitest'
import { EntregadorDeTokens, type MotorDaEntrega } from '../../src/main/conta/entregaDeTokens'
import { SincronizadorDaAgenda } from '../../src/main/conta/sincronizacaoAgenda'
import { GoogleOAuth, OAuthError } from '../../src/main/oauth/google'
import { MetaOAuthError } from '../../src/main/oauth/meta'
import { TikTokOAuthError } from '../../src/main/oauth/tiktok'
import type { VaultLike } from '../../src/main/vault/vault'

function motorFalso() {
  return {
    listarContas: vi.fn().mockResolvedValue([
      { id: 1, network: 'youtube', displayName: 'Canal', externalId: 'UC1', state: 'conectada' },
      { id: 3, network: 'instagram', displayName: 'IG', externalId: 'i1', state: 'conectada' },
      { id: 4, network: 'tiktok', displayName: 'TT', externalId: 't1', state: 'conectada' },
    ]),
    definirTokenDaConta: vi.fn().mockResolvedValue(undefined),
    marcarContaRequerAcao: vi.fn().mockResolvedValue(undefined),
  } satisfies MotorDaEntrega & Record<string, unknown>
}

describe('R5-B5 entrega de tokens', () => {
  it('test_r5_b5_renovacao_definitiva_marca_a_conta_como_requer_acao', async () => {
    const motor = motorFalso()
    const entregador = new EntregadorDeTokens({
      motor: () => motor,
      fontes: {
        youtube: {
          getAccessToken: async () => {
            throw new OAuthError('revogado', 'expirado')
          },
        },
        instagram: {
          getAccessToken: async () => {
            throw new MetaOAuthError('expirou', 'expirado')
          },
        },
        tiktok: {
          getAccessToken: async () => {
            throw new TikTokOAuthError('expirou', 'expirado')
          },
        },
      },
      registrar: vi.fn(),
    })
    await entregador.ciclo()
    expect(motor.marcarContaRequerAcao.mock.calls.map(([id]) => id)).toEqual([1, 3, 4])
  })

  it('test_r5_b5_falha_temporaria_nao_marca_a_conta', async () => {
    const motor = motorFalso()
    const entregador = new EntregadorDeTokens({
      motor: () => motor,
      fontes: {
        youtube: {
          getAccessToken: async () => {
            throw new Error('sem rede')
          },
        },
      },
      registrar: vi.fn(),
    })
    await entregador.ciclo()
    expect(motor.marcarContaRequerAcao).not.toHaveBeenCalled()
  })
})

describe('R5-B5 Google invalid_grant', () => {
  it('test_r5_b5_invalid_grant_na_renovacao_vira_erro_expirado', async () => {
    const guardado = new Map<string, string>([
      [
        'oauth.google',
        JSON.stringify({ accessToken: 'a', refreshToken: 'r', expiresAt: 0, scope: 's' }),
      ],
    ])
    const vault: VaultLike = {
      get: (k) => guardado.get(k),
      set: (k, v) => void guardado.set(k, v),
      delete: (k) => void guardado.delete(k),
    }
    const oauth = new GoogleOAuth({
      clientId: 'c',
      vault,
      openExternal: vi.fn(),
      fetch: async () => ({
        ok: false,
        status: 400,
        json: async () => ({ error: 'invalid_grant' }),
      }),
      now: () => 1_000_000,
    })
    await expect(oauth.getAccessToken()).rejects.toMatchObject({ codigo: 'expirado' })
  })
})

describe('R5-B5 agenda', () => {
  it('test_r5_b5_agenda_com_token_revogado_avisa_uma_vez_sem_revogar', async () => {
    const notificar = vi.fn()
    const sincronizarAgendaGoogle = vi.fn()
    const sincronizador = new SincronizadorDaAgenda({
      oauth: {
        getAccessToken: async () => {
          throw new OAuthError('revogado', 'expirado')
        },
      },
      motor: () => ({
        statusAgendaGoogle: async () => ({
          connected: true,
          calendarId: 'c',
          name: 'YouChannel',
          sync: 'tudo' as const,
        }),
        sincronizarAgendaGoogle,
      }),
      registrar: vi.fn(),
      notificar,
    })
    await sincronizador.ciclo()
    await sincronizador.ciclo()
    expect(notificar).toHaveBeenCalledTimes(1)
    expect(notificar.mock.calls[0][0].mensagem).toContain('Google Agenda')
    expect(sincronizarAgendaGoogle).not.toHaveBeenCalled()
  })
})

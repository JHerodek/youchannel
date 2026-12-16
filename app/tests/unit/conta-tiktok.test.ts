import { describe, expect, it, vi } from 'vitest'
import {
  ContaTikTok,
  NOME_CONTA_TIKTOK,
  type OAuthDoTikTok,
} from '../../src/main/conta/contaTikTok'
import type { MotorDaConta } from '../../src/main/conta/contaYoutube'
import type { ContaDaRede } from '../../src/shared/ipc'

function oauthFalso(
  openId = 'open-id-teste',
): OAuthDoTikTok & { disconnect: ReturnType<typeof vi.fn> } {
  return {
    connect: vi.fn().mockResolvedValue({ connected: true }),
    getAccessToken: vi.fn().mockResolvedValue('token-de-teste'),
    getOpenId: vi.fn().mockResolvedValue(openId),
    disconnect: vi.fn().mockResolvedValue(undefined),
  }
}

function motorFalso(contas: ContaDaRede[] = []) {
  return {
    listarContas: vi.fn().mockResolvedValue(contas),
    conectarConta: vi.fn(
      async (dados: { network?: string; display_name: string; external_id: string }) => ({
        id: 7,
        network: dados.network,
        displayName: dados.display_name,
        externalId: dados.external_id,
        state: 'conectada',
      }),
    ),
    desconectarConta: vi.fn().mockResolvedValue(undefined),
  }
}

describe('Conta do TikTok (RF-07)', () => {
  it('rf07_tiktok_conecta_com_open_id_como_id_externo_e_nome_generico', async () => {
    const oauth = oauthFalso('open-id-123')
    const motor = motorFalso()
    const conta = new ContaTikTok({ oauth, motor: () => motor as unknown as MotorDaConta })

    const nova = await conta.conectar()

    expect(oauth.connect).toHaveBeenCalledTimes(1)
    expect(oauth.getAccessToken).toHaveBeenCalled()
    expect(motor.conectarConta).toHaveBeenCalledWith({
      network: 'tiktok',
      display_name: NOME_CONTA_TIKTOK,
      external_id: 'open-id-123',
    })
    expect(nova.network).toBe('tiktok')
  })

  it('rf07_tiktok_desconectar_revoga_no_oauth_e_remove_do_motor', async () => {
    const oauth = oauthFalso()
    const contaTikTok: ContaDaRede = {
      id: 7,
      network: 'tiktok',
      displayName: NOME_CONTA_TIKTOK,
      externalId: 'open-id-teste',
      state: 'conectada',
    } as unknown as ContaDaRede
    const motor = motorFalso([contaTikTok])
    const conta = new ContaTikTok({ oauth, motor: () => motor as unknown as MotorDaConta })

    await conta.desconectar(7)

    expect(oauth.disconnect).toHaveBeenCalledTimes(1)
    expect(motor.desconectarConta).toHaveBeenCalledWith(7)
  })

  it('rf07_tiktok_desconectar_conta_inexistente_falha_sem_tocar_no_oauth', async () => {
    const oauth = oauthFalso()
    const motor = motorFalso([])
    const conta = new ContaTikTok({ oauth, motor: () => motor as unknown as MotorDaConta })

    await expect(conta.desconectar(99)).rejects.toThrow('conta não encontrada')
    expect(oauth.disconnect).not.toHaveBeenCalled()
  })
})

import { describe, expect, it, vi } from 'vitest'
import { buscarCanal } from '../../src/main/conta/contaYoutube'
import { ContaInstagram, ErroDePerfil, buscarPerfilMeta } from '../../src/main/conta/contaInstagram'
import type { FetchLike } from '../../src/main/oauth/google'

function fetchJson(dados: unknown, ok = true): FetchLike & ReturnType<typeof vi.fn> {
  return vi.fn(async () => ({
    ok,
    status: ok ? 200 : 400,
    json: async () => dados,
  })) as unknown as FetchLike & ReturnType<typeof vi.fn>
}

describe('conta do Instagram (RF-07, RN-08)', () => {
  it('rf07_instagram_registra_so_id_e_nome_no_motor', async () => {
    const motor = {
      listarContas: vi.fn(async () => []),
      conectarConta: vi.fn(async () => ({
        id: 1,
        network: 'instagram',
        displayName: 'Perfil X',
        externalId: '17841',
        state: 'conectada',
      })),
      desconectarConta: vi.fn(async () => undefined),
    }
    const conta = new ContaInstagram({
      oauth: {
        connect: vi.fn(async () => ({})),
        disconnect: vi.fn(async () => undefined),
        getAccessToken: async () => 'token-secreto',
      },
      fetch: fetchJson({ id: '17841', name: 'Perfil X' }),
      motor: () => motor,
    })

    await conta.conectar()

    expect(motor.conectarConta).toHaveBeenCalledWith({
      network: 'instagram',
      display_name: 'Perfil X',
      external_id: '17841',
    })
    expect(JSON.stringify(motor.conectarConta.mock.calls)).not.toContain('token-secreto')
  })

  it('rf07_instagram_desconectar_apaga_o_token_so_da_rede_instagram', async () => {
    const disconnect = vi.fn(async () => undefined)
    const motor = {
      listarContas: vi.fn(async () => [
        { id: 7, network: 'instagram', displayName: 'x', externalId: '1', state: 'conectada' },
      ]),
      conectarConta: vi.fn(),
      desconectarConta: vi.fn(async () => undefined),
    }
    const conta = new ContaInstagram({
      oauth: { connect: vi.fn(), disconnect, getAccessToken: vi.fn() },
      fetch: fetchJson({}),
      motor: () => motor,
    })
    await conta.desconectar(7)
    expect(disconnect).toHaveBeenCalledTimes(1)
    expect(motor.desconectarConta).toHaveBeenCalledWith(7)
  })

  it('rf07_instagram_perfil_sem_campos_vira_erro_claro', async () => {
    await expect(buscarPerfilMeta(fetchJson({ id: 1 }), 't')).rejects.toBeInstanceOf(ErroDePerfil)
    await expect(buscarPerfilMeta(fetchJson({}, false), 't')).rejects.toBeInstanceOf(ErroDePerfil)
  })

  it('rf07_get_de_perfil_e_canal_nao_envia_corpo: o fetch do Node recusa body em GET', async () => {
    const perfil = fetchJson({ id: '1', name: 'n' })
    await buscarPerfilMeta(perfil, 't')
    const [, init] = (perfil as unknown as { mock: { calls: [string, Record<string, unknown>][] } })
      .mock.calls[0]
    expect('body' in init).toBe(false)

    const canal = fetchJson({ items: [{ id: 'UC1', snippet: { title: 'Canal' } }] })
    await buscarCanal(canal, 't')
    const [, initCanal] = (
      canal as unknown as { mock: { calls: [string, Record<string, unknown>][] } }
    ).mock.calls[0]
    expect('body' in initCanal).toBe(false)
  })
})

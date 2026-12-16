// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { ContaDaRede, YouChannelApi } from '../../src/shared/ipc'
import { ContasPanel } from '../../src/renderer/src/features/accounts/ContasPanel'

afterEach(() => {
  cleanup()
  Reflect.deleteProperty(window, 'youchannel')
})

const conta: ContaDaRede = {
  id: 1,
  network: 'youtube',
  displayName: 'Canal',
  externalId: 'UC1',
  state: 'conectada',
}

function instalar(overrides: Partial<YouChannelApi> = {}) {
  const api = {
    listarContas: vi.fn().mockResolvedValue([]),
    conectarContaYoutube: vi.fn().mockResolvedValue(conta),
    desconectarConta: vi.fn().mockResolvedValue(undefined),
    ...overrides,
  }
  window.youchannel = api as unknown as YouChannelApi
  return api
}

describe('tela Contas (RF-07)', () => {
  it('rf07_conecta_o_youtube_e_mostra_o_canal', async () => {
    const api = instalar()
    render(<ContasPanel />)
    expect(await screen.findByText('Nenhum canal conectado.')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Conectar YouTube' }))
    expect(await screen.findByText('Canal')).toBeTruthy()
    expect(api.conectarContaYoutube).toHaveBeenCalledTimes(1)
  })

  it('rf07_desconecta_a_conta', async () => {
    const api = instalar({ listarContas: vi.fn().mockResolvedValue([conta]) })
    render(<ContasPanel />)
    fireEvent.click(await screen.findByRole('button', { name: 'Desconectar' }))
    await waitFor(() => expect(api.desconectarConta).toHaveBeenCalledWith(1))
    expect(await screen.findByText('Nenhum canal conectado.')).toBeTruthy()
  })

  it('rf07_falha_ao_conectar_mostra_erro', async () => {
    instalar({ conectarContaYoutube: vi.fn().mockRejectedValue(new Error('x')) })
    render(<ContasPanel />)
    await screen.findByText('Nenhum canal conectado.')
    fireEvent.click(screen.getByRole('button', { name: 'Conectar YouTube' }))
    expect(await screen.findByRole('alert')).toBeTruthy()
  })
})

// @vitest-environment jsdom
// R9-4: conta em `requer_acao` pode ser desconectada na tela Contas, o que limpa o aviso.
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { ContaDaRede, YouChannelApi } from '../../src/shared/ipc'
import { ContasPanel } from '../../src/renderer/src/features/accounts/ContasPanel'

afterEach(() => {
  cleanup()
  Reflect.deleteProperty(window, 'youchannel')
})

const conta = (network: ContaDaRede['network']): ContaDaRede =>
  ({
    id: 7,
    network,
    displayName: 'Meu canal',
    externalId: 'x7',
    state: 'requer_acao',
  }) as ContaDaRede

function instalar(overrides: Partial<YouChannelApi>) {
  window.youchannel = overrides as unknown as YouChannelApi
}

describe('R9-4: desconectar conta em requer_acao', () => {
  it.each(['youtube', 'instagram', 'tiktok'] as const)(
    'r9-4-botao-desconecta-a-conta-em-requer-acao-e-limpa-o-aviso (%s)',
    async (network) => {
      const desconectarConta = vi.fn().mockResolvedValue(undefined)
      instalar({
        listarContas: vi.fn().mockResolvedValue([conta(network)]),
        desconectarConta,
      })
      render(<ContasPanel />)

      fireEvent.click(await screen.findByRole('button', { name: 'Desconectar' }))

      await waitFor(() => expect(screen.queryByRole('listitem')).toBeNull())
      expect(desconectarConta).toHaveBeenCalledWith(7)
      expect(screen.queryByText(/precisa da sua ação/)).toBeNull()
      expect(screen.getByText('Nenhum canal conectado.')).toBeTruthy()
    },
  )

  it('r9-4-falha-ao-desconectar-mantem-o-aviso', async () => {
    instalar({
      listarContas: vi.fn().mockResolvedValue([conta('youtube')]),
      desconectarConta: vi.fn().mockRejectedValue(new Error('motor fora')),
    })
    render(<ContasPanel />)

    fireEvent.click(await screen.findByRole('button', { name: 'Desconectar' }))

    expect((await screen.findByRole('alert')).textContent).toContain('Não foi possível')
    expect(screen.getByRole('listitem').textContent).toContain('A conexão precisa da sua ação')
  })
})

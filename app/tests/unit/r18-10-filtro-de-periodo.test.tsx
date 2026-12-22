// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { PublicacaoResumo, YouChannelApi } from '../../src/shared/ipc'
import { CalendarioPage } from '../../src/renderer/src/features/calendar/CalendarioPage'

afterEach(() => {
  cleanup()
  Reflect.deleteProperty(window, 'youchannel')
})

const publicacao = (id: number, scheduledFor: string | null): PublicacaoResumo => ({
  id,
  itemId: id,
  itemName: `video-${id}.mp4`,
  accountId: 1,
  accountName: `Conta ${id}`,
  network: 'youtube',
  state: 'agendado',
  scheduledFor,
  externalId: null,
  url: null,
})

function instalar() {
  // 02:00 UTC do dia 18 ainda é dia 17 em São Paulo: o período vale no fuso do usuário (RN-09).
  const items = [
    publicacao(1, '2026-12-10T15:00:00Z'),
    publicacao(2, '2026-12-18T02:00:00Z'),
    publicacao(3, '2026-12-25T15:00:00Z'),
    publicacao(4, null),
  ]
  window.youchannel = {
    lerConfiguracoes: vi.fn().mockResolvedValue({ values: { timezone: 'America/Sao_Paulo' } }),
    listarPublicacoes: vi.fn().mockResolvedValue({ items, total: items.length }),
    listarCompromissos: vi.fn().mockResolvedValue({ items: [] }),
  } as unknown as YouChannelApi
}

async function abrirLista() {
  instalar()
  render(<CalendarioPage />)
  fireEvent.click(await screen.findByRole('button', { name: 'Lista' }))
}

const contas = () => [1, 2, 3, 4].filter((id) => screen.queryByText(`Conta ${id}`) !== null)

describe('Lista de publicações: filtro de período (EF seção 12)', () => {
  it('r18_10_filtra_a_lista_pelo_periodo_no_fuso_do_usuario', async () => {
    await abrirLista()
    expect(contas()).toEqual([1, 2, 3, 4])

    fireEvent.change(screen.getByLabelText('De'), { target: { value: '2026-12-11' } })
    expect(contas()).toEqual([2, 3])

    fireEvent.change(screen.getByLabelText('Até'), { target: { value: '2026-12-17' } })
    expect(contas()).toEqual([2])

    fireEvent.change(screen.getByLabelText('De'), { target: { value: '' } })
    expect(contas()).toEqual([1, 2])
  })
})

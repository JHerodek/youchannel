// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { PublicacaoResumo, YouChannelApi } from '../../src/shared/ipc'
import { CalendarioPage } from '../../src/renderer/src/features/calendar/CalendarioPage'

afterEach(() => {
  cleanup()
  vi.useRealTimers()
  Reflect.deleteProperty(window, 'youchannel')
})

const publicada: PublicacaoResumo = {
  id: 7,
  itemId: 1,
  itemName: 'video.mp4',
  accountId: 1,
  accountName: 'Conta de teste',
  network: 'youtube',
  state: 'publicado',
  scheduledFor: '2026-12-17T18:00:00Z',
  externalId: 'video000001',
  url: null,
}

function montar(publicacao: PublicacaoResumo) {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2026-12-16T15:00:00Z'))
  window.youchannel = {
    lerConfiguracoes: vi.fn().mockResolvedValue({ values: { timezone: 'America/Sao_Paulo' } }),
    listarPublicacoes: vi.fn().mockResolvedValue({ items: [publicacao], total: 1 }),
    listarCompromissos: vi.fn().mockResolvedValue({ items: [] }),
  } as unknown as YouChannelApi
  render(<CalendarioPage />)
}

describe('R12-4: aviso de visibilidade anterior no YouTube', () => {
  it('test_r12_4_mostra no calendário e na lista, com a visibilidade anterior', async () => {
    montar({ ...publicada, staleVisibility: 'public' })

    expect((await screen.findByText(/YouTube Studio/)).textContent).toContain('(Público)')
    fireEvent.click(screen.getByRole('button', { name: 'Lista' }))
    expect(screen.getByText(/YouTube Studio/).textContent).toContain('(Público)')
  })

  it('test_r12_4_sem mudança não mostra aviso', async () => {
    montar({ ...publicada, staleVisibility: null })

    await screen.findByLabelText('Nova data')
    expect(screen.queryByText(/YouTube Studio/)).toBeNull()
  })
})

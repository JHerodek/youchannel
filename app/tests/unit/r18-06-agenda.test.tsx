// @vitest-environment jsdom
import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { AgendaGoogle, YouChannelApi } from '../../src/shared/ipc'
import { AgendaGooglePanel } from '../../src/renderer/src/features/accounts/AgendaGooglePanel'

function instalarApi(status: AgendaGoogle): void {
  ;(window as unknown as { youchannel: Partial<YouChannelApi> }).youchannel = {
    statusAgendaGoogle: vi.fn(async () => status),
    lerConfiguracoes: vi.fn(async () => ({ values: { timezone: 'America/Sao_Paulo' } })),
  } as unknown as Partial<YouChannelApi>
}

const CONECTADA: AgendaGoogle = {
  connected: true,
  calendarId: 'agenda',
  name: 'YouChannel',
  sync: 'tudo',
}

describe('R18-06: agenda na tela de Contas (RF-31)', () => {
  afterEach(() => {
    cleanup()
    delete (window as unknown as { youchannel?: unknown }).youchannel
  })

  it('rf31_mostra_o_ultimo_ciclo_e_o_aviso_de_recorrencia', async () => {
    instalarApi({
      ...CONECTADA,
      lastSyncAt: '2026-12-22T15:30:00+00:00',
      recurring: ['Live semanal'],
    })
    render(<AgendaGooglePanel />)
    expect((await screen.findByText(/^Último ciclo:/)).textContent).toMatch(/22\/12\/2026/)
    const aviso = screen.getByText(/só a primeira ocorrência/)
    expect(aviso.textContent).toContain('Live semanal')
  })

  it('rf31_sem_ciclo_mostra_nunca_e_nenhum_aviso', async () => {
    instalarApi(CONECTADA)
    render(<AgendaGooglePanel />)
    expect(await screen.findByText('Último ciclo: nunca')).toBeTruthy()
    expect(screen.queryByText(/só a primeira ocorrência/)).toBeNull()
  })
})

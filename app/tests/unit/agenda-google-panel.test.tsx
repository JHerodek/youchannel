// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { AgendaGoogle, YouChannelApi } from '../../src/shared/ipc'
import { AgendaGooglePanel } from '../../src/renderer/src/features/accounts/AgendaGooglePanel'
import { TEXTOS } from '../../src/renderer/src/lib/strings'

function instalarApi(status: AgendaGoogle, conectar?: () => Promise<AgendaGoogle>): void {
  ;(window as unknown as { youchannel: Partial<YouChannelApi> }).youchannel = {
    statusAgendaGoogle: vi.fn(async () => status),
    conectarAgendaGoogle: conectar ?? vi.fn(async () => status),
  } as unknown as Partial<YouChannelApi>
}

describe('AgendaGooglePanel (RF-31)', () => {
  afterEach(() => {
    cleanup()
    delete (window as unknown as { youchannel?: unknown }).youchannel
  })

  it('rf31_mostra_o_botao_quando_a_agenda_nao_esta_conectada', async () => {
    instalarApi({ connected: false, calendarId: null, name: 'YouChannel', sync: 'tudo' })
    render(<AgendaGooglePanel />)
    expect(!!(await screen.findByRole('button', { name: TEXTOS.agendaGoogle.conectar }))).toBe(true)
  })

  it('rf31_conectar_mostra_a_agenda_criada', async () => {
    const conectada: AgendaGoogle = {
      connected: true,
      calendarId: 'agenda',
      name: 'YouChannel',
      sync: 'tudo',
    }
    instalarApi(
      { connected: false, calendarId: null, name: 'YouChannel', sync: 'tudo' },
      vi.fn(async () => conectada),
    )
    render(<AgendaGooglePanel />)
    fireEvent.click(await screen.findByRole('button', { name: TEXTOS.agendaGoogle.conectar }))
    await waitFor(() =>
      expect(screen.getByText(TEXTOS.agendaGoogle.conectada('YouChannel'))).toBeTruthy(),
    )
  })

  it('rf31_falha_ao_conectar_mostra_erro_sem_travar_o_botao', async () => {
    instalarApi(
      { connected: false, calendarId: null, name: 'YouChannel', sync: 'tudo' },
      vi.fn(async () => {
        throw new Error('falhou')
      }),
    )
    render(<AgendaGooglePanel />)
    fireEvent.click(await screen.findByRole('button', { name: TEXTOS.agendaGoogle.conectar }))
    expect((await screen.findByRole('alert')).textContent).toContain(
      TEXTOS.agendaGoogle.erroConectar,
    )
    expect(
      (screen.getByRole('button', { name: TEXTOS.agendaGoogle.conectar }) as HTMLButtonElement)
        .disabled,
    ).toBe(false)
  })
})

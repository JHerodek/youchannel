// @vitest-environment jsdom
// Agenda apagada no Google pode ser recriada pelo painel, só por ação do usuário (RF-31, R10-6).
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { AgendaGoogle, YouChannelApi } from '../../src/shared/ipc'
import { ContaAgenda } from '../../src/main/conta/contaAgenda'
import { TEXTOS_MAIN } from '../../src/main/textos'
import { AgendaGooglePanel } from '../../src/renderer/src/features/accounts/AgendaGooglePanel'
import { TEXTOS } from '../../src/renderer/src/lib/strings'

const CONECTADA: AgendaGoogle = {
  connected: true,
  calendarId: 'agenda-2',
  name: 'YouChannel',
  sync: 'tudo',
}
const AUSENTE: AgendaGoogle = { ...CONECTADA, connected: false, calendarId: 'agenda-1' }

function instalarApi(status: () => AgendaGoogle) {
  const conectar = vi.fn(async () => CONECTADA)
  ;(window as unknown as { youchannel: Partial<YouChannelApi> }).youchannel = {
    statusAgendaGoogle: vi.fn(async () => status()),
    conectarAgendaGoogle: conectar,
  } as unknown as Partial<YouChannelApi>
  return conectar
}

describe('recriar a agenda apagada (R10-6)', () => {
  afterEach(() => {
    cleanup()
    delete (window as unknown as { youchannel?: unknown }).youchannel
  })

  it('r10_6_agenda_ausente_mostra_o_botao_recriar_e_so_cria_no_clique', async () => {
    const conectar = instalarApi(() => AUSENTE)
    render(<AgendaGooglePanel />)
    const botao = await screen.findByRole('button', { name: 'Recriar agenda' })
    expect(conectar).not.toHaveBeenCalled()
    fireEvent.click(botao)
    await waitFor(() =>
      expect(screen.getByText(TEXTOS.agendaGoogle.conectada('YouChannel'))).toBeTruthy(),
    )
    expect(conectar).toHaveBeenCalledTimes(1)
  })

  it('r10_6_ausencia_detectada_depois_de_aberto_aparece_ao_voltar_o_foco', async () => {
    let estado = CONECTADA
    instalarApi(() => estado)
    render(<AgendaGooglePanel />)
    await screen.findByText(TEXTOS.agendaGoogle.conectada('YouChannel'))
    estado = AUSENTE
    fireEvent.focus(window)
    expect(!!(await screen.findByRole('button', { name: 'Recriar agenda' }))).toBe(true)
  })

  it('r10_6_recriar_retoma_a_sincronizacao', async () => {
    const aoConectar = vi.fn()
    const conta = new ContaAgenda({
      oauth: { connect: async () => ({}), getAccessToken: async () => 'token' },
      motor: () => ({ statusAgendaGoogle: vi.fn(), criarAgendaGoogle: async () => CONECTADA }),
      aoConectar,
    })
    await conta.conectar()
    expect(aoConectar).toHaveBeenCalledTimes(1)
  })

  it('r10_6_o_aviso_orienta_o_botao_recriar_agenda', () => {
    expect(TEXTOS_MAIN.agendaGoogle.mensagemAgendaAusente).toContain('Recriar agenda')
  })
})

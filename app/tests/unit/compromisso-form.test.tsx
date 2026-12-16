// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { YouChannelApi } from '../../src/shared/ipc'
import { CompromissoForm } from '../../src/renderer/src/features/appointments/CompromissoForm'
import { TEXTOS } from '../../src/renderer/src/lib/strings'

function instalarApi(criarCompromisso: ReturnType<typeof vi.fn>): void {
  ;(window as unknown as { youchannel: Partial<YouChannelApi> }).youchannel = {
    criarCompromisso,
  } as unknown as Partial<YouChannelApi>
}

describe('CompromissoForm (RF-30)', () => {
  afterEach(() => {
    cleanup()
    delete (window as unknown as { youchannel?: unknown }).youchannel
  })

  it('rf30_formulario_exige_titulo', async () => {
    const criar = vi.fn()
    instalarApi(criar)
    render(
      <CompromissoForm
        dia="2026-12-16"
        fuso="America/Sao_Paulo"
        onSalvo={vi.fn()}
        onFechar={vi.fn()}
      />,
    )
    fireEvent.click(screen.getByRole('button', { name: TEXTOS.compromissos.salvar }))
    expect((await screen.findByRole('alert')).textContent).toContain(TEXTOS.compromissos.erroTitulo)
    expect(criar).not.toHaveBeenCalled()
  })

  it('rf30_formulario_rejeita_fim_nao_posterior_ao_inicio', async () => {
    const criar = vi.fn()
    instalarApi(criar)
    render(
      <CompromissoForm
        dia="2026-12-16"
        fuso="America/Sao_Paulo"
        onSalvo={vi.fn()}
        onFechar={vi.fn()}
      />,
    )
    fireEvent.change(screen.getAllByRole('textbox')[0], {
      target: { value: 'Reunião' },
    })
    fireEvent.change(screen.getByLabelText(TEXTOS.compromissos.inicio), {
      target: { value: '10:00' },
    })
    fireEvent.change(screen.getByLabelText(TEXTOS.compromissos.fim), {
      target: { value: '09:00' },
    })
    fireEvent.click(screen.getByRole('button', { name: TEXTOS.compromissos.salvar }))
    expect((await screen.findByRole('alert')).textContent).toContain(TEXTOS.compromissos.erroFim)
    expect(criar).not.toHaveBeenCalled()
  })

  it('rf30_formulario_envia_datas_em_utc', async () => {
    const criado = { id: 3 }
    const criar = vi.fn().mockResolvedValue(criado)
    const onSalvo = vi.fn()
    instalarApi(criar)
    render(
      <CompromissoForm
        dia="2026-12-16"
        fuso="America/Sao_Paulo"
        onSalvo={onSalvo}
        onFechar={vi.fn()}
      />,
    )
    fireEvent.change(screen.getAllByRole('textbox')[0], {
      target: { value: 'Gravação' },
    })
    fireEvent.click(screen.getByRole('button', { name: TEXTOS.compromissos.salvar }))
    await waitFor(() => expect(onSalvo).toHaveBeenCalledWith(criado))
    expect(criar).toHaveBeenCalledWith(
      expect.objectContaining({
        kind: 'gravacao',
        title: 'Gravação',
        allDay: false,
        startsAt: '2026-12-16T12:00:00.000Z',
        endsAt: '2026-12-16T13:00:00.000Z',
        reminderMinutes: null,
      }),
    )
  })
})

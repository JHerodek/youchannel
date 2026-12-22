// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { CompromissoForm } from '../../src/renderer/src/features/appointments/CompromissoForm'
import { TEXTOS } from '../../src/renderer/src/lib/strings'
import type { Compromisso, YouChannelApi } from '../../src/shared/ipc'

// 14:00 em São Paulo (17:00Z).
const comHorario: Compromisso = {
  id: 7,
  state: 'ativo',
  kind: 'gravacao',
  title: 'Gravar episódio',
  allDay: false,
  startsAt: '2027-01-14T17:00:00.000Z',
  endsAt: '2027-01-14T18:00:00.000Z',
  location: null,
  link: null,
  notes: null,
  reminderMinutes: 30,
}

function instalarApi(api: Record<string, unknown>): void {
  ;(window as unknown as { youchannel: Partial<YouChannelApi> }).youchannel =
    api as Partial<YouChannelApi>
}

const formulario = (fuso: string, compromisso: Compromisso) => (
  <CompromissoForm
    dia="2027-01-14"
    fuso={fuso}
    compromisso={compromisso}
    onSalvo={vi.fn()}
    onFechar={vi.fn()}
  />
)

async function trocaFusoERenomeia(compromisso: Compromisso): Promise<unknown> {
  const atualizar = vi.fn().mockResolvedValue(compromisso)
  instalarApi({ atualizarCompromisso: atualizar })
  const { rerender } = render(formulario('America/Sao_Paulo', compromisso))
  // O usuário salva outro fuso nas Configurações e volta: o formulário continua aberto.
  rerender(formulario('Europe/Lisbon', compromisso))
  fireEvent.change(screen.getByLabelText(TEXTOS.compromissos.campoTitulo), {
    target: { value: 'Outro título' },
  })
  fireEvent.click(screen.getByRole('button', { name: TEXTOS.compromissos.salvar }))
  await waitFor(() => expect(atualizar).toHaveBeenCalled())
  return atualizar.mock.calls[0][1]
}

describe('R12-50: compromisso e troca de fuso (RN-09, RF-30)', () => {
  afterEach(() => {
    cleanup()
    delete (window as unknown as { youchannel?: unknown }).youchannel
  })

  it('test_r12_50_trocar_o_fuso_com_o_formulario_aberto_nao_desloca_o_horario', async () => {
    expect(await trocaFusoERenomeia(comHorario)).toMatchObject({
      title: 'Outro título',
      startsAt: comHorario.startsAt,
      endsAt: comHorario.endsAt,
    })
  })

  it('test_r12_50_dia_inteiro_aberto_grava_a_mesma_data_no_fuso_novo', async () => {
    const diaInteiro = {
      ...comHorario,
      allDay: true,
      startsAt: '2027-01-14T03:00:00.000Z',
      endsAt: '2027-01-15T03:00:00.000Z',
    }
    // Meia-noite de 14/01 no fuso novo, o mesmo que o motor grava ao salvar o fuso.
    expect(await trocaFusoERenomeia(diaInteiro)).toMatchObject({
      startsAt: '2027-01-14T00:00:00.000Z',
      endsAt: '2027-01-15T00:00:00.000Z',
    })
  })
})

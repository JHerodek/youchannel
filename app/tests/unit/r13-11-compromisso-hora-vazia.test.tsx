// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { CompromissoForm } from '../../src/renderer/src/features/appointments/CompromissoForm'
import { TEXTOS } from '../../src/renderer/src/lib/strings'
import type { YouChannelApi } from '../../src/shared/ipc'

function abrir(): ReturnType<typeof vi.fn> {
  const criar = vi.fn().mockResolvedValue({})
  ;(window as unknown as { youchannel: Partial<YouChannelApi> }).youchannel = {
    criarCompromisso: criar,
  }
  render(
    <CompromissoForm
      dia="2026-12-22"
      fuso="America/Sao_Paulo"
      onSalvo={vi.fn()}
      onFechar={vi.fn()}
    />,
  )
  fireEvent.change(screen.getByLabelText(TEXTOS.compromissos.campoTitulo), {
    target: { value: 'Gravar episódio' },
  })
  return criar
}

const apagar = (rotulo: string) =>
  fireEvent.change(screen.getByLabelText(rotulo), { target: { value: '' } })

const salvar = () =>
  fireEvent.click(screen.getByRole('button', { name: TEXTOS.compromissos.salvar }))

describe('R13-11: hora apagada no formulário de compromisso (RF-30)', () => {
  afterEach(() => {
    cleanup()
    delete (window as unknown as { youchannel?: unknown }).youchannel
  })

  it.each([
    ['inicio', TEXTOS.compromissos.inicio],
    ['fim', TEXTOS.compromissos.fim],
  ])('test_r13_11_%s_vazio_mostra_erro_e_nao_chama_o_ipc', async (_campo, rotulo) => {
    const criar = abrir()
    apagar(rotulo)
    salvar()
    expect((await screen.findByRole('alert')).textContent).toBe(TEXTOS.compromissos.erroHorario)
    expect(criar).not.toHaveBeenCalled()
  })

  it('test_r13_11_dia_inteiro_ignora_a_hora_apagada', async () => {
    const criar = abrir()
    apagar(TEXTOS.compromissos.inicio)
    apagar(TEXTOS.compromissos.fim)
    fireEvent.click(screen.getByLabelText(TEXTOS.compromissos.diaInteiro))
    salvar()
    await waitFor(() => expect(criar).toHaveBeenCalled())
  })
})

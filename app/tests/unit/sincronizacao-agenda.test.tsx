// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import {
  type AgendaGoogle,
  validaModoDeSincronizacao,
  type YouChannelApi,
} from '../../src/shared/ipc'
import { SincronizacaoDaAgenda } from '../../src/renderer/src/features/accounts/SincronizacaoDaAgenda'
import { TEXTOS } from '../../src/renderer/src/lib/strings'

function instalarApi(
  estado: AgendaGoogle,
  definir?: (modo: AgendaGoogle['sync']) => Promise<AgendaGoogle>,
): ReturnType<typeof vi.fn> {
  const definirSincronizacaoAgenda = vi.fn(
    definir ?? (async (modo: AgendaGoogle['sync']) => ({ ...estado, sync: modo })),
  )
  ;(window as unknown as { youchannel: Partial<YouChannelApi> }).youchannel = {
    statusAgendaGoogle: vi.fn(async () => estado),
    definirSincronizacaoAgenda,
  } as unknown as Partial<YouChannelApi>
  return definirSincronizacaoAgenda
}

describe('escolha do que sincronizar (RF-31)', () => {
  afterEach(() => {
    cleanup()
    delete (window as unknown as { youchannel?: unknown }).youchannel
  })

  it('rf31_mostra_o_modo_salvo', async () => {
    instalarApi({ connected: true, calendarId: 'a', name: 'YouChannel', sync: 'compromissos' })
    render(<SincronizacaoDaAgenda />)
    const select = (await screen.findByLabelText(
      TEXTOS.agendaGoogle.sincronizar,
    )) as HTMLSelectElement
    await waitFor(() => expect(select.value).toBe('compromissos'))
  })

  it('rf31_escolher_envia_o_modo_ao_app', async () => {
    const definir = instalarApi({
      connected: true,
      calendarId: 'a',
      name: 'YouChannel',
      sync: 'tudo',
    })
    render(<SincronizacaoDaAgenda />)
    const select = await screen.findByLabelText(TEXTOS.agendaGoogle.sincronizar)
    fireEvent.change(select, { target: { value: 'publicacoes' } })
    await waitFor(() => expect(definir).toHaveBeenCalledWith('publicacoes'))
  })

  it('rf31_falha_ao_salvar_volta_ao_modo_anterior_e_avisa', async () => {
    instalarApi(
      { connected: true, calendarId: 'a', name: 'YouChannel', sync: 'tudo' },
      async () => {
        throw new Error('motor fora')
      },
    )
    render(<SincronizacaoDaAgenda />)
    const select = (await screen.findByLabelText(
      TEXTOS.agendaGoogle.sincronizar,
    )) as HTMLSelectElement
    fireEvent.change(select, { target: { value: 'publicacoes' } })
    expect((await screen.findByRole('alert')).textContent).toContain(
      TEXTOS.agendaGoogle.erroSincronizar,
    )
    await waitFor(() => expect(select.value).toBe('tudo'))
  })

  it('rf31_valida_o_modo_do_canal', () => {
    expect(validaModoDeSincronizacao(['publicacoes'])).toBe('publicacoes')
    expect(() => validaModoDeSincronizacao(['tudo-e-mais'])).toThrow()
    expect(() => validaModoDeSincronizacao([])).toThrow()
  })
})

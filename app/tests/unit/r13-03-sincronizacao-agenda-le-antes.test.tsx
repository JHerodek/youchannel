// @vitest-environment jsdom
// A escolha de sincronização só aparece depois de lida do motor, e a leitura é repetida (RF-31, R13-03).
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { AgendaGoogle, YouChannelApi } from '../../src/shared/ipc'
import { SincronizacaoDaAgenda } from '../../src/renderer/src/features/accounts/SincronizacaoDaAgenda'
import { TEXTOS } from '../../src/renderer/src/lib/strings'

const AGENDA: AgendaGoogle = {
  connected: true,
  calendarId: 'agenda',
  name: 'YouChannel',
  sync: 'compromissos',
}

function instalarApi(falhas: number) {
  let restantes = falhas
  const api = {
    statusAgendaGoogle: vi.fn(async () => {
      if (restantes-- > 0) throw new Error('o motor ainda não está pronto')
      return AGENDA
    }),
    definirSincronizacaoAgenda: vi.fn(async () => AGENDA),
  }
  ;(window as unknown as { youchannel: Partial<YouChannelApi> }).youchannel = api
  return api
}

const seletor = () => screen.getByRole('combobox') as HTMLSelectElement
const avancar = (ms: number) => act(async () => void (await vi.advanceTimersByTimeAsync(ms)))

describe('SincronizacaoDaAgenda (RF-31, R13-03)', () => {
  beforeEach(() => {
    vi.useFakeTimers()
  })

  afterEach(() => {
    cleanup()
    vi.useRealTimers()
    delete (window as unknown as { youchannel?: unknown }).youchannel
  })

  it('r13_03_nao_mostra_o_padrao_e_repete_ate_ler', async () => {
    const api = instalarApi(3)
    render(<SincronizacaoDaAgenda />)
    for (let i = 0; i < 20 && seletor().value !== 'compromissos'; i++) {
      expect(seletor().value).toBe('')
      expect(seletor().disabled).toBe(true)
      await avancar(500)
    }
    expect(seletor().value).toBe('compromissos')
    expect(seletor().disabled).toBe(false)
    expect(screen.queryByText(TEXTOS.agendaGoogle.erroLerSincronizacao)).toBeNull()
    expect(api.statusAgendaGoogle).toHaveBeenCalledTimes(4)
    expect(api.definirSincronizacaoAgenda).not.toHaveBeenCalled()
  })

  it('r13_03_mostra_erro_com_tentar_de_novo', async () => {
    const api = instalarApi(1)
    render(<SincronizacaoDaAgenda />)
    await avancar(0)
    expect(screen.getByText(TEXTOS.agendaGoogle.erroLerSincronizacao)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: TEXTOS.agendaGoogle.tentarDeNovo }))
    await avancar(0)
    expect(seletor().value).toBe('compromissos')
    expect(screen.queryByText(TEXTOS.agendaGoogle.erroLerSincronizacao)).toBeNull()
    await avancar(5000)
    expect(api.statusAgendaGoogle).toHaveBeenCalledTimes(2)
  })

  it('r13_03_para_de_repetir_ao_sair_da_tela', async () => {
    const api = instalarApi(Number.POSITIVE_INFINITY)
    const { unmount } = render(<SincronizacaoDaAgenda />)
    await avancar(0)
    unmount()
    await avancar(5000)
    expect(api.statusAgendaGoogle).toHaveBeenCalledTimes(1)
  })
})

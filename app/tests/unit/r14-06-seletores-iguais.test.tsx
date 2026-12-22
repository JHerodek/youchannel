// @vitest-environment jsdom
// Os seletores de sincronização de Contas e Configurações mostram a mesma escolha (RF-31, R14-06).
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { AgendaGoogle, YouChannelApi } from '../../src/shared/ipc'
import { SincronizacaoDaAgenda } from '../../src/renderer/src/features/accounts/SincronizacaoDaAgenda'
import { TEXTOS } from '../../src/renderer/src/lib/strings'

const AGENDA: AgendaGoogle = {
  connected: true,
  calendarId: 'agenda',
  name: 'YouChannel',
  sync: 'tudo',
}

function instalarApi(api: Partial<YouChannelApi>): void {
  ;(window as unknown as { youchannel: Partial<YouChannelApi> }).youchannel = api
}

const seletores = () => screen.getAllByRole('combobox') as HTMLSelectElement[]

function duasInstancias() {
  return render(
    <>
      <SincronizacaoDaAgenda />
      <SincronizacaoDaAgenda />
    </>,
  )
}

describe('seletores de sincronização iguais (RF-31, R14-06)', () => {
  afterEach(() => {
    cleanup()
    delete (window as unknown as { youchannel?: unknown }).youchannel
  })

  it('rf31_r14_06_mudar_um_seletor_atualiza_o_outro', async () => {
    instalarApi({
      statusAgendaGoogle: vi.fn(async () => AGENDA),
      definirSincronizacaoAgenda: vi.fn(async (sync) => ({ ...AGENDA, sync })),
    })
    duasInstancias()
    await waitFor(() => expect(seletores().map((s) => s.value)).toEqual(['tudo', 'tudo']))

    fireEvent.change(seletores()[0], { target: { value: 'compromissos' } })
    await waitFor(() =>
      expect(seletores().map((s) => s.value)).toEqual(['compromissos', 'compromissos']),
    )

    fireEvent.change(seletores()[1], { target: { value: 'publicacoes' } })
    await waitFor(() =>
      expect(seletores().map((s) => s.value)).toEqual(['publicacoes', 'publicacoes']),
    )
  })

  it('rf31_r14_06_falha_ao_gravar_nao_muda_o_outro', async () => {
    instalarApi({
      statusAgendaGoogle: vi.fn(async () => AGENDA),
      definirSincronizacaoAgenda: vi.fn(async () => {
        throw new Error('motor fora')
      }),
    })
    duasInstancias()
    await waitFor(() => expect(seletores().map((s) => s.value)).toEqual(['tudo', 'tudo']))

    fireEvent.change(seletores()[0], { target: { value: 'compromissos' } })
    await screen.findByRole('alert')
    expect(seletores().map((s) => s.value)).toEqual(['tudo', 'tudo'])
    expect(screen.getAllByRole('alert')).toHaveLength(1)
  })

  it('rf31_r14_06_leitura_antiga_nao_desfaz_a_escolha_gravada', async () => {
    let responder: (estado: AgendaGoogle) => void = () => {}
    const lenta = new Promise<AgendaGoogle>((resolve) => (responder = resolve))
    instalarApi({
      statusAgendaGoogle: vi
        .fn<() => Promise<AgendaGoogle>>()
        .mockResolvedValueOnce(AGENDA)
        .mockReturnValueOnce(lenta),
      definirSincronizacaoAgenda: vi.fn(async (sync) => ({ ...AGENDA, sync })),
    })
    duasInstancias()
    await waitFor(() => expect(seletores()[0].value).toBe('tudo'))

    fireEvent.change(screen.getAllByLabelText(TEXTOS.agendaGoogle.sincronizar)[0], {
      target: { value: 'compromissos' },
    })
    await waitFor(() => expect(seletores()[1].value).toBe('compromissos'))

    await act(async () => responder(AGENDA))
    expect(seletores().map((s) => s.value)).toEqual(['compromissos', 'compromissos'])
  })
})

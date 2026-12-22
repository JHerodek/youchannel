// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { YouChannelApi } from '../../src/shared/ipc'
import { ReviewPage } from '../../src/renderer/src/features/review/ReviewPage'
import { EVENTO_CONFIGURACOES_SALVAS } from '../../src/renderer/src/features/settings/eventoDeConfiguracoes'

afterEach(() => {
  cleanup()
  Reflect.deleteProperty(window, 'youchannel')
})

const item = {
  id: 7,
  sourcePath: 'C:/videos/aula.mp4',
  state: 'transcrito',
  durationMs: 2000,
  approvedAt: null,
  scheduledFor: null,
}

// Domingo 10:00 em São Paulo e domingo 10:00 em Lisboa (inverno).
const PICO_SAO_PAULO = { momentoUtc: '2030-01-06T13:00:00Z' }
const PICO_LISBOA = { momentoUtc: '2030-01-06T10:00:00Z' }

async function abrir(lerProximoPico: ReturnType<typeof vi.fn>) {
  const valores = { timezone: 'America/Sao_Paulo' }
  window.youchannel = {
    listarVideos: vi.fn().mockResolvedValue({ items: [item], total: 1 }),
    lerConfiguracoes: vi.fn(async () => ({ values: { ...valores } })),
    lerRevisao: vi
      .fn()
      .mockResolvedValue({ item, transcript: null, metadata: [], redesDaRegra: ['youtube'] }),
    listarMiniaturas: vi.fn().mockResolvedValue({ items: [] }),
    listarEtapas: vi.fn().mockResolvedValue({}),
    lerProximoPico,
  } as unknown as YouChannelApi
  render(<ReviewPage />)
  const seletor = await screen.findByRole('combobox', { name: 'Vídeo a revisar' })
  fireEvent.change(seletor, { target: { value: '7' } })
  await waitFor(() => expect(lerProximoPico).toHaveBeenCalled())
  return {
    salvarFusoDeLisboa: () =>
      act(async () => {
        valores.timezone = 'Europe/Lisbon'
        window.dispatchEvent(new Event(EVENTO_CONFIGURACOES_SALVAS))
      }),
  }
}

const campoHorario = () => screen.getByLabelText('Agendar para') as HTMLInputElement

describe('R12-49 A2: a sugestão de pico acompanha o fuso (RF-11, RN-09)', () => {
  it('test_rf11_r12_49_pico_e_pedido_de_novo_ao_salvar_o_fuso', async () => {
    const lerProximoPico = vi
      .fn()
      .mockResolvedValueOnce(PICO_SAO_PAULO)
      .mockResolvedValue(PICO_LISBOA)
    const { salvarFusoDeLisboa } = await abrir(lerProximoPico)
    await waitFor(() => expect(campoHorario().value).toBe('2030-01-06T10:00'))

    await salvarFusoDeLisboa()

    expect(lerProximoPico).toHaveBeenCalledTimes(2)
    expect(lerProximoPico).toHaveBeenLastCalledWith('youtube', 7)
    await waitFor(() => expect(campoHorario().value).toBe('2030-01-06T10:00'))
  })

  it('test_rf11_r12_49_horario_digitado_nao_e_sobrescrito', async () => {
    const lerProximoPico = vi
      .fn()
      .mockResolvedValueOnce(PICO_SAO_PAULO)
      .mockResolvedValue(PICO_LISBOA)
    const { salvarFusoDeLisboa } = await abrir(lerProximoPico)
    await screen.findByText(/^Próximo horário sugerido: /)
    fireEvent.change(campoHorario(), { target: { value: '2030-03-03T15:30' } })

    await salvarFusoDeLisboa()

    expect(campoHorario().value).toBe('2030-03-03T15:30')
    const sugestao = await screen.findByText(/^Próximo horário sugerido: /)
    expect(sugestao.textContent).toContain('10:00')
  })

  it('test_rf11_r12_49_resposta_atrasada_do_fuso_antigo_e_descartada', async () => {
    let responderAntiga!: (valor: typeof PICO_SAO_PAULO) => void
    const lerProximoPico = vi
      .fn()
      .mockReturnValueOnce(
        new Promise((resolve) => {
          responderAntiga = resolve
        }),
      )
      .mockResolvedValue(PICO_LISBOA)
    const { salvarFusoDeLisboa } = await abrir(lerProximoPico)

    await salvarFusoDeLisboa()
    await act(async () => responderAntiga(PICO_SAO_PAULO))

    await waitFor(() => expect(campoHorario().value).toBe('2030-01-06T10:00'))
  })
})

// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { YouChannelApi } from '../../src/shared/ipc'
import { ReviewPage } from '../../src/renderer/src/features/review/ReviewPage'

afterEach(() => {
  cleanup()
  Reflect.deleteProperty(window, 'youchannel')
})

const revisao = {
  item: {
    id: 7,
    sourcePath: 'C:/videos/aula.mp4',
    state: 'transcrito',
    durationMs: 2000,
    approvedAt: null,
    scheduledFor: null,
  },
  transcript: null,
  redesDaRegra: [],
  metadata: [],
}

const quadros = [
  {
    id: 11,
    kind: 'thumbnail',
    tempoS: 1.2,
    escolhida: true,
    dataUrl: 'data:image/jpeg;base64,AA==',
  },
  {
    id: 12,
    kind: 'thumbnail',
    tempoS: 3.4,
    escolhida: false,
    dataUrl: 'data:image/jpeg;base64,BB==',
  },
  { id: 13, kind: 'capa', tempoS: null, escolhida: false, dataUrl: 'data:image/jpeg;base64,CC==' },
]

function instalar(
  listarMiniaturas: YouChannelApi['listarMiniaturas'],
  escolherMiniatura = vi.fn(),
) {
  const api = {
    listarVideos: vi.fn().mockResolvedValue({
      items: [
        {
          id: 7,
          sourcePath: 'C:/videos/aula.mp4',
          state: 'transcrito',
          durationMs: 2000,
          scheduledFor: null,
        },
      ],
      total: 1,
    }),
    lerRevisao: vi.fn().mockResolvedValue(revisao),
    listarMiniaturas,
    escolherMiniatura,
  }
  window.youchannel = api as unknown as YouChannelApi
  return api
}

async function abrirVideo() {
  render(<ReviewPage />)
  const seletor = await screen.findByRole('combobox', { name: 'Vídeo a revisar' })
  fireEvent.change(seletor, { target: { value: '7' } })
  await screen.findByText('Quadro e capa')
}

describe('RF-20: tela Revisão mostra quadros e capa', () => {
  it('rf20_mostra_quadros_e_marca_a_escolhida', async () => {
    instalar(vi.fn().mockResolvedValue({ items: quadros }))
    await abrirVideo()

    await screen.findByTestId('miniatura-11')
    expect(screen.getByText('Escolhida')).toBeTruthy()
    const outra = within(screen.getByTestId('miniatura-12'))
    expect(outra.getByRole('button', { name: 'Usar esta' })).toBeTruthy()
    expect(within(screen.getByTestId('miniatura-13')).getByText(/Capa/)).toBeTruthy()
  })

  it('rf20_escolher_chama_o_motor_e_atualiza_a_marca', async () => {
    const escolherMiniatura = vi
      .fn()
      .mockResolvedValue({ items: quadros.map((q) => ({ ...q, escolhida: q.id === 12 })) })
    const api = instalar(vi.fn().mockResolvedValue({ items: quadros }), escolherMiniatura)
    await abrirVideo()

    await screen.findByTestId('miniatura-12')
    fireEvent.click(
      within(screen.getByTestId('miniatura-12')).getByRole('button', { name: 'Usar esta' }),
    )
    await waitFor(() => expect(api.escolherMiniatura).toHaveBeenCalledWith(7, 12))
    await waitFor(() =>
      expect(within(screen.getByTestId('miniatura-12')).getByText('Escolhida')).toBeTruthy(),
    )
  })

  it('rf20_erro_ao_listar_mostra_aviso_sem_derrubar_a_revisao', async () => {
    instalar(vi.fn().mockRejectedValue(new Error('motor fora')))
    await abrirVideo()

    expect(
      await screen.findByText('Não foi possível carregar os quadros. Tente abrir o vídeo de novo.'),
    ).toBeTruthy()
    expect(screen.getByText('Transcrição')).toBeTruthy()
  })
})

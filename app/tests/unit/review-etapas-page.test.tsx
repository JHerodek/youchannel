// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { EtapasDoVideo, RevisaoDoVideo, YouChannelApi } from '../../src/shared/ipc'
import { ReviewPage } from '../../src/renderer/src/features/review/ReviewPage'

afterEach(() => {
  cleanup()
  Reflect.deleteProperty(window, 'youchannel')
})

const revisao: RevisaoDoVideo = {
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

const estadosIniciais: EtapasDoVideo = {
  corte: { ativa: true, personalizada: false },
  reenquadramento: { ativa: false, personalizada: true },
  legendas: { ativa: false, personalizada: false },
  quadros: { ativa: false, personalizada: false },
}

function instalar(salvarEtapas = vi.fn().mockResolvedValue(estadosIniciais)) {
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
    listarMiniaturas: vi.fn().mockResolvedValue({ items: [] }),
    listarEtapas: vi.fn().mockResolvedValue(estadosIniciais),
    salvarEtapas,
  }
  window.youchannel = api as unknown as YouChannelApi
  return api
}

async function abrirVideo() {
  render(<ReviewPage />)
  const seletor = await screen.findByRole('combobox', { name: 'Vídeo a revisar' })
  fireEvent.change(seletor, { target: { value: '7' } })
  await screen.findByText('Etapas de edição')
}

describe('RF-22: tela Revisão troca as etapas de um vídeo', () => {
  it('rf22_mostra_o_estado_de_cada_etapa', async () => {
    instalar()
    await abrirVideo()

    expect(
      (screen.getByRole('combobox', { name: 'Cortar silêncios' }) as HTMLSelectElement).value,
    ).toBe('padrao')
    expect(
      (screen.getByRole('combobox', { name: 'Reenquadrar para 9:16' }) as HTMLSelectElement).value,
    ).toBe('desligada')
    expect(
      (screen.getByRole('combobox', { name: 'Legendas queimadas' }) as HTMLSelectElement).value,
    ).toBe('padrao')
  })

  it('rf22_salva_so_as_etapas_que_mudaram', async () => {
    const api = instalar()
    await abrirVideo()

    fireEvent.change(screen.getByRole('combobox', { name: 'Legendas queimadas' }), {
      target: { value: 'ligada' },
    })
    fireEvent.change(screen.getByRole('combobox', { name: 'Reenquadrar para 9:16' }), {
      target: { value: 'padrao' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Salvar etapas' }))

    await waitFor(() =>
      expect(api.salvarEtapas).toHaveBeenCalledWith(7, { legendas: true, reenquadramento: null }),
    )
    expect(
      await screen.findByText('Etapas salvas. A edição deste vídeo roda de novo.'),
    ).toBeTruthy()
  })

  it('rf22_sem_mudanca_nao_chama_o_motor', async () => {
    const api = instalar()
    await abrirVideo()

    fireEvent.click(screen.getByRole('button', { name: 'Salvar etapas' }))
    expect(await screen.findByText('Nenhuma etapa mudou.')).toBeTruthy()
    expect(api.salvarEtapas).not.toHaveBeenCalled()
  })

  it('rf22_erro_ao_salvar_mostra_aviso', async () => {
    instalar(vi.fn().mockRejectedValue(new Error('409')))
    await abrirVideo()

    fireEvent.change(screen.getByRole('combobox', { name: 'Legendas queimadas' }), {
      target: { value: 'desligada' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Salvar etapas' }))
    expect(
      await screen.findByText(
        'Não foi possível salvar as etapas. Confira se o vídeo já foi transcrito.',
      ),
    ).toBeTruthy()
  })
})

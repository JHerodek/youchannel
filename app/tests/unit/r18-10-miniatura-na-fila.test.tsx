// @vitest-environment jsdom
import { cleanup, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { JobResumo, MiniaturaDaRevisao, YouChannelApi } from '../../src/shared/ipc'
import { QueuePage } from '../../src/renderer/src/features/queue/QueuePage'

afterEach(() => {
  cleanup()
  vi.useRealTimers()
  Reflect.deleteProperty(window, 'youchannel')
})

const job = (id: number, itemId: number | null, state = 'na_fila'): JobResumo => ({
  id,
  itemId,
  kind: 'transcrever',
  state,
  progress: 0,
  attempts: 0,
  error: null,
  result: null,
})

const miniatura = (id: number, escolhida: boolean): MiniaturaDaRevisao => ({
  id,
  kind: 'quadro',
  tempoS: 1,
  escolhida,
  dataUrl: `data:image/jpeg;base64,img${id}`,
})

describe('Fila: miniatura do item (EF seção 12)', () => {
  it('r18_10_mostra_a_miniatura_escolhida_do_item', async () => {
    window.youchannel = {
      listarJobs: vi.fn().mockResolvedValue({ items: [job(1, 9), job(2, null)], total: 2 }),
      listarMiniaturas: vi
        .fn()
        .mockResolvedValue({ items: [miniatura(1, false), miniatura(2, true)] }),
    } as unknown as YouChannelApi
    render(<QueuePage />)

    const imagem = await screen.findByRole('img', { name: 'Miniatura do vídeo 9' })
    expect(imagem.getAttribute('src')).toBe('data:image/jpeg;base64,img2')
    expect(screen.getAllByRole('img')).toHaveLength(1)
  })

  it('r18_10_so_rele_as_miniaturas_quando_um_job_do_item_termina', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const listarJobs = vi.fn().mockResolvedValue({ items: [job(1, 9)], total: 1 })
    const listarMiniaturas = vi.fn().mockResolvedValue({ items: [] })
    window.youchannel = { listarJobs, listarMiniaturas } as unknown as YouChannelApi
    render(<QueuePage />)

    await vi.advanceTimersByTimeAsync(3500)
    expect(listarMiniaturas).toHaveBeenCalledTimes(1)

    listarMiniaturas.mockResolvedValue({ items: [miniatura(3, false)] })
    listarJobs.mockResolvedValue({ items: [job(1, 9, 'concluido')], total: 1 })
    await vi.advanceTimersByTimeAsync(1500)
    await waitFor(() => expect(screen.getByRole('img')).toBeTruthy())
    expect(listarMiniaturas).toHaveBeenCalledTimes(2)
  })
})

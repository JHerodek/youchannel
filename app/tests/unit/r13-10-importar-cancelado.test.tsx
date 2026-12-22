// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { JobResumo, YouChannelApi } from '../../src/shared/ipc'
import {
  ImportPage,
  INTERVALO_CONSULTA_MS,
} from '../../src/renderer/src/features/import/ImportPage'
import { jobEstaConcluido } from '../../src/renderer/src/features/import/importacao'
import { TEXTOS } from '../../src/renderer/src/lib/strings'

afterEach(() => {
  cleanup()
  vi.useRealTimers()
  Reflect.deleteProperty(window, 'youchannel')
})

const cancelado: JobResumo = {
  id: 1,
  itemId: null,
  kind: 'importar',
  state: 'cancelado',
  progress: 0,
  attempts: 0,
  error: null,
  result: null,
}

describe('R13-10: importação cancelada na Fila', () => {
  it('r13_10: cancelado é estado final da importação', () => {
    expect(jobEstaConcluido({ state: 'cancelado' })).toBe(true)
  })

  it('r13_10: a tela para de consultar e mostra a mensagem de cancelamento', async () => {
    vi.useFakeTimers()
    const buscarJob = vi.fn().mockResolvedValue(cancelado)
    window.youchannel = {
      importarCaminhos: vi.fn().mockResolvedValue({ jobId: 1 }),
      caminhoDoArquivo: vi.fn(() => '/videos/a.mp4'),
      buscarJob,
    } as unknown as YouChannelApi
    render(<ImportPage />)

    fireEvent.drop(screen.getByTestId('zona-de-soltar'), {
      dataTransfer: { files: [new File(['x'], 'a.mp4')] },
    })
    await act(() => vi.advanceTimersByTimeAsync(0))
    await act(() => vi.advanceTimersByTimeAsync(INTERVALO_CONSULTA_MS * 3))

    expect(buscarJob).toHaveBeenCalledTimes(1)
    expect(screen.getByRole('status').textContent).toBe(TEXTOS.importar.cancelado)
    expect(screen.queryByText(TEXTOS.importar.ignorados)).toBeNull()
  })
})

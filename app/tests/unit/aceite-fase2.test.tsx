// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { readdirSync, readFileSync, statSync } from 'node:fs'
import { join } from 'node:path'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { JobResumo, ListaDeJobs, YouChannelApi } from '../../src/shared/ipc'
import { QueuePage } from '../../src/renderer/src/features/queue/QueuePage'

afterEach(() => {
  cleanup()
  Reflect.deleteProperty(window, 'youchannel')
})

const job = (sobrescrita: Partial<JobResumo>): JobResumo => ({
  id: 1,
  itemId: null,
  kind: 'transcrever',
  state: 'na_fila',
  progress: 0,
  attempts: 0,
  error: null,
  result: null,
  ...sobrescrita,
})

describe('aceite da Fase 2 (F2-4-T07)', () => {
  it('rnf02_clique_na_fila_com_500_itens_chega_ao_motor_em_ate_200_ms', async () => {
    const jobs = Array.from({ length: 500 }, (_, indice) => job({ id: indice + 1 }))
    const lista: ListaDeJobs = { items: jobs, total: 500 }
    const acaoNoJob = vi.fn().mockResolvedValue(job({ id: 1, state: 'pausado' }))
    window.youchannel = {
      listarJobs: vi.fn().mockResolvedValue(lista),
      acaoNoJob,
    } as unknown as YouChannelApi

    render(<QueuePage />)
    await screen.findAllByRole('listitem')
    expect(screen.getAllByRole('listitem')).toHaveLength(500)

    const linha = screen.getAllByRole('listitem')[0] as HTMLElement
    const botao = within(linha).getAllByRole('button')[0] as HTMLElement
    // Mede a resposta ao clique: a página chama o motor de forma síncrona, antes do primeiro await.
    const inicio = performance.now()
    fireEvent.click(botao)
    const decorrido = performance.now() - inicio

    expect(acaoNoJob).toHaveBeenCalledTimes(1)
    expect(decorrido).toBeLessThanOrEqual(200)
  })

  it('rnf05_app_nao_faz_processamento_pesado_no_main_nem_no_renderer', () => {
    // FFmpeg e Whisper só rodam no motor (fila de jobs), nunca no processo main nem no renderer.
    const raizes = [
      join(__dirname, '..', '..', 'src', 'main'),
      join(__dirname, '..', '..', 'src', 'renderer'),
    ]
    // Procura chamadas e imports, não textos da interface: ex.: 'ffmpeg' como comando ou módulo.
    const proibido = /['"`](ffmpeg|ffprobe)['"`]|(from|require\(|import\()\s*['"][^'"]*whisper/i
    const achados: string[] = []

    const percorrer = (pasta: string): void => {
      for (const nome of readdirSync(pasta)) {
        const caminho = join(pasta, nome)
        if (statSync(caminho).isDirectory()) {
          percorrer(caminho)
        } else if (/\.(ts|tsx)$/.test(nome) && proibido.test(readFileSync(caminho, 'utf8'))) {
          achados.push(caminho)
        }
      }
    }
    raizes.forEach(percorrer)

    expect(achados).toEqual([])
  })
})

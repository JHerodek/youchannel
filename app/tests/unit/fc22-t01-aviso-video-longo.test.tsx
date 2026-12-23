// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { EngineHttp } from '../../src/main/engine/http'
import type { YouChannelApi } from '../../src/shared/ipc'
import { ImportPage } from '../../src/renderer/src/features/import/ImportPage'
import { ReviewPage } from '../../src/renderer/src/features/review/ReviewPage'

afterEach(() => {
  cleanup()
  Reflect.deleteProperty(window, 'youchannel')
})

const item = (id: number, nome: string, warnings: string[]) => ({
  id,
  source_path: `/videos/${nome}`,
  state: 'transcrito',
  duration_ms: 2000,
  approved_at: null,
  scheduled_for: null,
  warnings,
})

const longo = item(7, 'longo.mp4', ['duracao_acima_de_15_min', 'tamanho_acima_de_2_gb'])
const antigo = item(3, 'antigo.mp4', ['duracao_acima_de_15_min'])

/** Motor falso com as respostas HTTP no formato da API: a cadeia passa pelo mapeamento do main. */
function motor(): EngineHttp {
  const respostas: Record<string, unknown> = {
    '/api/v1/jobs/1': {
      id: 1,
      item_id: null,
      kind: 'importar',
      state: 'concluido',
      progress: 100,
      attempts: 1,
      error: null,
      result: { imported: 1, item_ids: [7], ignored: [] },
    },
    '/api/v1/videos': { items: [longo, antigo], total: 2, limit: 200, offset: 0 },
    '/api/v1/videos/7/revisao': { item: longo, transcript: null, metadata: [] },
  }
  return new EngineHttp({
    baseUrl: 'http://127.0.0.1:1',
    token: 't',
    fetch: (async (url: string) =>
      new Response(JSON.stringify(respostas[new URL(url).pathname]))) as typeof fetch,
  })
}

const DURACAO = /mais de 15 min.*não há garantia/i
const TAMANHO = /mais de 2 GB.*não há garantia/i

describe('aviso de vídeo longo ou grande (RF-01, RNF-12)', () => {
  it('test_rf01_aviso_de_video_longo_aparece: na Importação, só para o item recém-importado', async () => {
    const http = motor()
    window.youchannel = {
      escolherItensParaImportar: vi.fn().mockResolvedValue(['/videos/longo.mp4']),
      importarCaminhos: vi.fn().mockResolvedValue({ jobId: 1 }),
      buscarJob: (id: number) => http.buscarJob(id),
      listarVideos: () => http.listarVideos(),
    } as unknown as YouChannelApi
    render(<ImportPage />)

    fireEvent.click(screen.getByRole('button', { name: 'Escolher arquivos' }))

    expect((await screen.findByText(DURACAO)).textContent).toContain('/videos/longo.mp4')
    expect(screen.getByText(TAMANHO)).toBeTruthy()
    expect(screen.queryByText(/antigo\.mp4/)).toBeNull()
  })

  it('test_rf01_aviso_de_video_longo_aparece: na Revisão do item', async () => {
    const http = motor()
    window.youchannel = {
      listarVideos: () => http.listarVideos(),
      lerRevisao: (id: number) => http.lerRevisao(id),
      lerConfiguracoes: vi.fn().mockResolvedValue({ values: { timezone: 'America/Sao_Paulo' } }),
      listarMiniaturas: vi.fn().mockResolvedValue({ items: [] }),
      listarEtapas: vi.fn().mockResolvedValue({}),
      urlDoVideo: vi.fn().mockResolvedValue('youchannel-video://item/7'),
    } as unknown as YouChannelApi
    render(<ReviewPage />)

    const seletor = await screen.findByRole('combobox', { name: 'Vídeo a revisar' })
    fireEvent.change(seletor, { target: { value: '7' } })

    expect(await screen.findByText(DURACAO)).toBeTruthy()
    expect(screen.getByText(TAMANHO)).toBeTruthy()
  })
})

// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { EngineHttp } from '../../src/main/engine/http'
import type { YouChannelApi } from '../../src/shared/ipc'
import { ReviewPage } from '../../src/renderer/src/features/review/ReviewPage'

afterEach(() => {
  cleanup()
  Reflect.deleteProperty(window, 'youchannel')
})

const limites = {
  titleMax: 100,
  descriptionMax: 5000,
  tagsTotalMax: 500,
  tagMax: 100,
  forbiddenChars: '<>',
  hashtagsMax: 60,
  mentionsMax: null,
  descriptionUtf16: false,
}

describe('R12-39: metadados manuais na Revisão', () => {
  it('r12-39-mostra-formulario-vazio-para-as-redes-da-regra-sem-geracao', async () => {
    const item = {
      id: 7,
      sourcePath: 'C:/videos/aula.mp4',
      state: 'transcrito',
      durationMs: 2000,
      approvedAt: null,
      scheduledFor: null,
    }
    const revisao = {
      item,
      transcript: null,
      metadata: [],
      redesDaRegra: ['youtube', 'instagram'],
      redesSemMetadados: [
        { network: 'youtube', limits: limites },
        { network: 'instagram', limits: null },
      ],
    }
    const editarMetadados = vi.fn().mockResolvedValue(revisao)
    window.youchannel = {
      listarVideos: vi.fn().mockResolvedValue({ items: [item], total: 1 }),
      lerConfiguracoes: vi.fn().mockResolvedValue({ values: {} }),
      lerRevisao: vi.fn().mockResolvedValue(revisao),
      listarMiniaturas: vi.fn().mockResolvedValue({ items: [] }),
      listarEtapas: vi.fn().mockResolvedValue({}),
      lerProximoPico: vi.fn().mockResolvedValue({ momentoUtc: null }),
      editarMetadados,
    } as unknown as YouChannelApi
    render(<ReviewPage />)
    const seletor = await screen.findByRole('combobox', { name: 'Vídeo a revisar' })
    fireEvent.change(seletor, { target: { value: '7' } })

    const titulos = await screen.findAllByLabelText('Título')
    expect(titulos).toHaveLength(2)
    expect((titulos[0] as HTMLInputElement).value).toBe('')

    // RN-04: os limites valem também no formulário vazio.
    fireEvent.change(titulos[0]!, { target: { value: 'x'.repeat(101) } })
    const salvar = screen.getAllByRole('button', {
      name: 'Salvar metadados',
    })[0] as HTMLButtonElement
    expect(salvar.disabled).toBe(true)

    fireEvent.change(titulos[0]!, { target: { value: 'Meu título' } })
    fireEvent.click(salvar)
    await waitFor(() =>
      expect(editarMetadados).toHaveBeenCalledWith(7, 'youtube', {
        title: 'Meu título',
        description: '',
        hashtags: [],
        tags: [],
      }),
    )
  })

  it('r12-39-cliente-do-motor-le-as-redes-sem-metadados', async () => {
    const fetch = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          item: { id: 7, source_path: 'a', state: 'transcrito' },
          transcript: null,
          metadata: [],
          networks_without_metadata: [{ network: 'youtube', limits: null }],
        }),
      ),
    )
    const cliente = new EngineHttp({ baseUrl: 'http://127.0.0.1:9', token: 'tok', fetch })

    const revisao = await cliente.lerRevisao(7)

    expect(revisao.redesSemMetadados).toEqual([{ network: 'youtube', limits: null }])
  })
})

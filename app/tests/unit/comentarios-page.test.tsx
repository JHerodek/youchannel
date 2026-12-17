// @vitest-environment jsdom
import { cleanup, fireEvent, render, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { ComentariosPage } from '../../src/renderer/src/features/comments/ComentariosPage'
import { TEXTOS } from '../../src/renderer/src/lib/strings'
import type { AnaliseDeComentarios } from '../../src/shared/ipc'

const ANALISE: AnaliseDeComentarios = {
  inicio: null,
  fim: null,
  categorias: { critica: 2, sugestao: 1 },
  temas: [{ tema: 'iluminação', mencoes: 4, exemplos: ['a luz está escura'] }],
  videos: [
    {
      videoId: 'v1',
      categorias: { critica: 2 },
      exemplos: { critica: ['áudio baixo'] },
    },
  ],
  ultimaColeta: '2026-12-16T10:00:00',
  ultimaAnalise: null,
  analiseSemanal: true,
}

function montarApi(analise: AnaliseDeComentarios = ANALISE) {
  const api = {
    lerAnaliseComentarios: vi.fn().mockResolvedValue(analise),
    analisarComentarios: vi.fn().mockResolvedValue({ jobId: 7 }),
  }
  Object.assign(window, { youchannel: api })
  return api
}

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})

describe('ComentariosPage (RF-34)', () => {
  it('mostra temas com menções, categorias e exemplos por vídeo', async () => {
    montarApi()
    const { container } = render(<ComentariosPage />)
    await waitFor(() => {
      expect(container.textContent).toContain('iluminação')
    })
    expect(container.textContent).toContain('4 menções')
    expect(container.textContent).toContain('a luz está escura')
    expect(container.textContent).toContain('Críticas: 2')
    expect(container.textContent).toContain('áudio baixo')
  })

  it('pede a análise do motor sem período quando o usuário não escolhe datas', async () => {
    const api = montarApi()
    render(<ComentariosPage />)
    await waitFor(() => expect(api.lerAnaliseComentarios).toHaveBeenCalledWith(null, null))
  })

  it('não consulta quando a data inicial é depois da final', async () => {
    const api = montarApi()
    const { container, getByLabelText, getByText } = render(<ComentariosPage />)
    await waitFor(() => expect(api.lerAnaliseComentarios).toHaveBeenCalledTimes(1))
    fireEvent.change(getByLabelText(TEXTOS.comentarios.inicio), {
      target: { value: '2026-12-20' },
    })
    fireEvent.change(getByLabelText(TEXTOS.comentarios.fim), {
      target: { value: '2026-12-10' },
    })
    fireEvent.click(getByText(TEXTOS.comentarios.aplicar))
    expect(container.textContent).toContain(TEXTOS.comentarios.erroPeriodo)
    expect(api.lerAnaliseComentarios).toHaveBeenCalledTimes(1)
  })

  it('"Analisar agora" só enfileira e avisa o usuário', async () => {
    const api = montarApi()
    const { container, getByText } = render(<ComentariosPage />)
    await waitFor(() => expect(api.lerAnaliseComentarios).toHaveBeenCalled())
    fireEvent.click(getByText(TEXTOS.comentarios.analisar))
    await waitFor(() => {
      expect(container.textContent).toContain(TEXTOS.comentarios.analiseEnfileirada)
    })
    expect(api.analisarComentarios).toHaveBeenCalledTimes(1)
  })

  it('mostra o estado vazio quando não há comentários', async () => {
    montarApi({
      ...ANALISE,
      categorias: { critica: 0 },
      temas: [],
      videos: [],
      ultimaColeta: null,
    })
    const { container } = render(<ComentariosPage />)
    await waitFor(() => expect(container.textContent).toContain(TEXTOS.comentarios.vazio))
    expect(container.textContent).toContain(TEXTOS.comentarios.semColeta)
  })
})

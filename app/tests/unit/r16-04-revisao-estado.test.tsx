// @vitest-environment jsdom
// R16-04: etapas e descarte na tela Revisão respeitam o estado do item (RF-05, RF-21).
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { EtapasDoVideo, RevisaoDoVideo, YouChannelApi } from '../../src/shared/ipc'
import {
  INTERVALO_LISTA_VIDEOS_MS,
  ReviewPage,
} from '../../src/renderer/src/features/review/ReviewPage'
import { EVENTO_CONFIGURACOES_SALVAS } from '../../src/renderer/src/features/settings/eventoDeConfiguracoes'

afterEach(() => {
  cleanup()
  Reflect.deleteProperty(window, 'youchannel')
})

const etapas: EtapasDoVideo = {
  corte: { ativa: true, personalizada: false },
  reenquadramento: { ativa: false, personalizada: false },
  legendas: { ativa: false, personalizada: false },
  quadros: { ativa: false, personalizada: false },
}

async function abrir(state: string, descartarRevisao = vi.fn()) {
  const item = {
    id: 7,
    sourcePath: 'C:/videos/aula.mp4',
    state,
    durationMs: 2000,
    approvedAt: null,
    scheduledFor: null,
  }
  const revisao: RevisaoDoVideo = { item, transcript: null, redesDaRegra: [], metadata: [] }
  window.youchannel = {
    listarVideos: vi.fn().mockResolvedValue({ items: [item], total: 1 }),
    lerConfiguracoes: vi.fn().mockResolvedValue({ values: {} }),
    lerRevisao: vi.fn().mockResolvedValue(revisao),
    listarMiniaturas: vi.fn().mockResolvedValue({ items: [] }),
    listarEtapas: vi.fn().mockResolvedValue(etapas),
    listarJobs: vi.fn().mockResolvedValue({ items: [] }),
    descartarRevisao,
  } as unknown as YouChannelApi
  render(<ReviewPage />)
  const seletor = await screen.findByRole('combobox', { name: 'Vídeo a revisar' })
  fireEvent.change(seletor, { target: { value: '7' } })
  await screen.findByText('Etapas de edição')
}

const botao = (name: string): HTMLButtonElement =>
  screen.getByRole('button', { name }) as HTMLButtonElement

describe('R16-04: etapas e descarte por estado do item', () => {
  it.each(['concluido', 'descartado'])('rf21_etapas_desabilitadas_em_%s', async (estado) => {
    await abrir(estado)

    expect(botao('Salvar etapas').disabled).toBe(true)
    expect(
      (screen.getByRole('combobox', { name: 'Cortar silêncios' }) as HTMLSelectElement).disabled,
    ).toBe(true)
    expect(screen.getByText('Este vídeo está encerrado: as etapas não mudam mais.')).toBeTruthy()
  })

  it.each([
    ['importado', 'Só dá para descartar depois que o vídeo for transcrito.'],
    ['concluido', 'Este vídeo já foi concluído: não há o que descartar.'],
    ['descartado', 'Este vídeo já foi descartado.'],
  ])('rf05_descartar_desabilitado_em_%s_com_motivo', async (estado, motivo) => {
    await abrir(estado)

    expect(botao('Descartar').disabled).toBe(true)
    expect(screen.getByText(motivo)).toBeTruthy()
  })

  it.each(['transcrito', 'aprovado'])('rf05_botoes_habilitados_em_%s', async (estado) => {
    await abrir(estado)

    expect(botao('Salvar etapas').disabled).toBe(false)
    expect(botao('Descartar').disabled).toBe(false)
  })

  it('rf05_descarte_recusado_com_409_mostra_mensagem_clara', async () => {
    await abrir('aprovado', vi.fn().mockRejectedValue(new Error('motor: HTTP 409: envio')))

    fireEvent.click(botao('Descartar'))

    expect(
      await screen.findByText(
        'O vídeo não pode ser descartado agora: há um envio em andamento ou ele mudou de estado. Aguarde um instante e tente de novo.',
      ),
    ).toBeTruthy()
  })
})

describe('R16-04: etapas relidas com o vídeo aberto (RF-22)', () => {
  const ligada: EtapasDoVideo = { ...etapas, legendas: { ativa: true, personalizada: true } }
  const escolha = (name: string): HTMLSelectElement =>
    screen.getByRole('combobox', { name }) as HTMLSelectElement

  it('rf22_job_concluido_recarrega_as_etapas_sem_perder_a_escolha_nao_salva', async () => {
    await abrir('transcrito')
    fireEvent.change(escolha('Cortar silêncios'), { target: { value: 'desligada' } })
    vi.mocked(window.youchannel.listarEtapas).mockResolvedValue(ligada)
    vi.mocked(window.youchannel.listarJobs).mockResolvedValue({
      items: [{ id: 5, itemId: 7, kind: 'legendar', state: 'concluido' }],
    } as never)

    await waitFor(() => expect(escolha('Legendas queimadas').value).toBe('ligada'), {
      timeout: INTERVALO_LISTA_VIDEOS_MS * 2,
    })
    expect(escolha('Cortar silêncios').value).toBe('desligada')
  })

  it('rf22_configuracoes_salvas_recarregam_as_etapas', async () => {
    await abrir('transcrito')
    await waitFor(() => expect(escolha('Legendas queimadas').value).toBe('padrao'))
    vi.mocked(window.youchannel.listarEtapas).mockResolvedValue(ligada)

    fireEvent(window, new Event(EVENTO_CONFIGURACOES_SALVAS))

    await waitFor(() => expect(escolha('Legendas queimadas').value).toBe('ligada'))
  })
})

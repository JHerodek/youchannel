// @vitest-environment jsdom
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { EngineHttp } from '../../src/main/engine/http'
import { type IpcMainLike, registerVideoHandlers } from '../../src/main/ipc'
import { repassarVideo } from '../../src/main/video/protocolo'
import { IPC_CHANNELS, type YouChannelApi } from '../../src/shared/ipc'
import { ReviewPage } from '../../src/renderer/src/features/review/ReviewPage'

afterEach(() => {
  cleanup()
  Reflect.deleteProperty(window, 'youchannel')
})

async function abrirRevisao() {
  const item = {
    id: 7,
    sourcePath: 'C:/videos/aula.mp4',
    state: 'transcrito',
    durationMs: 2000,
    approvedAt: null,
    scheduledFor: null,
  }
  const urlDoVideo = vi.fn().mockResolvedValue('youchannel-video://item/7')
  window.youchannel = {
    listarVideos: vi.fn().mockResolvedValue({ items: [item], total: 1 }),
    lerConfiguracoes: vi.fn().mockResolvedValue({ values: { timezone: 'America/Sao_Paulo' } }),
    lerRevisao: vi
      .fn()
      .mockResolvedValue({ item, transcript: null, metadata: [], redesDaRegra: [] }),
    listarMiniaturas: vi.fn().mockResolvedValue({ items: [] }),
    listarEtapas: vi.fn().mockResolvedValue({}),
    urlDoVideo,
  } as unknown as YouChannelApi
  render(<ReviewPage />)
  const seletor = await screen.findByRole('combobox', { name: 'Vídeo a revisar' })
  fireEvent.change(seletor, { target: { value: '7' } })
  await waitFor(() => expect(urlDoVideo).toHaveBeenCalledWith(7))
}

describe('R18-10: player do derivado na Revisão (EF seção 12)', () => {
  it('r18_10_mostra_o_player_do_video_aberto', async () => {
    await abrirRevisao()

    const player = await screen.findByLabelText('Vídeo que será publicado')
    expect(player.tagName).toBe('VIDEO')
    expect(player.getAttribute('src')).toBe('youchannel-video://item/7')
    expect(player.hasAttribute('controls')).toBe(true)
  })

  it('r18_10_avisa_quando_o_video_nao_toca', async () => {
    await abrirRevisao()

    fireEvent.error(await screen.findByLabelText('Vídeo que será publicado'))

    expect(screen.getByRole('alert').textContent).toContain('Não foi possível reproduzir')
  })

  it('r18_10_canal_valida_o_id_e_nao_devolve_caminho', async () => {
    const canais = new Map<string, (evento: unknown, ...args: unknown[]) => unknown>()
    registerVideoHandlers({
      handle: (canal: string, fn: (evento: unknown, ...args: unknown[]) => unknown) =>
        void canais.set(canal, fn),
    } as unknown as IpcMainLike)
    const urlDoVideo = canais.get(IPC_CHANNELS.urlDoVideo)!

    expect(await urlDoVideo({}, 7)).toBe('youchannel-video://item/7')
    for (const invalido of ['7', -1, 1.5, '../segredo']) {
      expect(() => urlDoVideo({}, invalido)).toThrow()
    }
  })

  it('r18_10_main_repassa_ao_motor_com_token_e_range', async () => {
    const fetch = vi.fn().mockResolvedValue(new Response('2345', { status: 206 }))
    const motor = new EngineHttp({ baseUrl: 'http://127.0.0.1:1', token: 't', fetch })

    const resposta = await repassarVideo(
      new Request('youchannel-video://item/7', { headers: { Range: 'bytes=2-5' } }),
      () => motor,
    )

    expect(resposta.status).toBe(206)
    const [url, opcoes] = fetch.mock.calls[0] as [string, RequestInit]
    expect(url).toBe('http://127.0.0.1:1/api/v1/videos/7/video')
    expect(opcoes.headers).toEqual({ Authorization: 'Bearer t', Range: 'bytes=2-5' })
  })

  it('r18_10_main_recusa_url_fora_do_formato_e_motor_ausente', async () => {
    const video = vi.fn()
    for (const url of [
      'youchannel-video://item/abc',
      'youchannel-video://item/7/../8x',
      'youchannel-video://outro/7',
      'youchannel-video://item/0',
    ]) {
      const resposta = await repassarVideo(new Request(url), () => ({ video }))
      expect(resposta.status).toBe(404)
    }
    expect(video).not.toHaveBeenCalled()

    const resposta = await repassarVideo(new Request('youchannel-video://item/7'), () => {
      throw new Error('o motor ainda não está pronto')
    })
    expect(resposta.status).toBe(502)
  })

  it('r18_10_csp_libera_midia_so_do_protocolo_proprio', () => {
    const html = readFileSync(resolve(__dirname, '../../src/renderer/index.html'), 'utf8')
    expect(html).toContain('media-src youchannel-video:')
  })
})

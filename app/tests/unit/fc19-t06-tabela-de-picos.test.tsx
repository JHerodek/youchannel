// @vitest-environment jsdom
// R19-V8 (RF-11): a tabela de horários de pico é vista, editada e restaurada em Configurações.
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { EngineHttp } from '../../src/main/engine/http'
import { type IpcMainLike, registerPeakTableHandlers } from '../../src/main/ipc'
import { IPC_CHANNELS, type TabelaDePico, type YouChannelApi } from '../../src/shared/ipc'
import { SugestoesDePicoPanel } from '../../src/renderer/src/features/settings/SugestoesDePicoPanel'
import { TabelaDePicoPanel } from '../../src/renderer/src/features/settings/TabelaDePicoPanel'

afterEach(() => {
  cleanup()
  Reflect.deleteProperty(window, 'youchannel')
})

function tabela(rede: string, janelas: TabelaDePico['janelas']): TabelaDePico {
  return {
    rede,
    janelas,
    fonte: {
      titulo: `Estudo ${rede}`,
      url: `https://exemplo.test/${rede}`,
      periodo: `periodo ${rede}`,
    },
  }
}

const youtube = tabela('youtube', [{ dia: 6, inicio: 10, fim: 11 }])
const tiktok = tabela('tiktok', [{ dia: 1, inicio: 14, fim: 18 }])

function instalar(overrides: Partial<YouChannelApi> = {}) {
  const api = {
    lerTabelaDePicos: vi.fn().mockResolvedValue([youtube, tiktok]),
    gravarJanelasDePico: vi.fn((rede: string, janelas: TabelaDePico['janelas']) =>
      Promise.resolve(tabela(rede, janelas)),
    ),
    restaurarPicoPadrao: vi.fn().mockResolvedValue(youtube),
    ...overrides,
  }
  window.youchannel = api as unknown as YouChannelApi
  return api
}

const rede = async (nome: string) => within(await screen.findByRole('group', { name: nome }))

describe('RF-11: tabela de horários de pico no app', () => {
  it('rf11_mostra_cada_rede_com_janelas_e_fonte', async () => {
    instalar()
    render(<TabelaDePicoPanel />)
    const grupo = await rede('YouTube')
    expect((grupo.getByLabelText('Dia') as HTMLSelectElement).value).toBe('6')
    expect((grupo.getByLabelText('Das (hora)') as HTMLInputElement).value).toBe('10')
    expect((grupo.getByLabelText('Até (hora)') as HTMLInputElement).value).toBe('11')
    expect(grupo.getByText(/Estudo youtube/)).toBeTruthy()
    expect(grupo.getByText(/periodo youtube/)).toBeTruthy()
    expect(grupo.getByText(/https:\/\/exemplo\.test\/youtube/)).toBeTruthy()
    expect(screen.queryByRole('group', { name: 'Instagram' })).toBeNull()
  })

  it('rf11_edita_adiciona_remove_e_salva_so_a_rede', async () => {
    const api = instalar()
    render(<TabelaDePicoPanel />)
    const grupo = await rede('YouTube')
    fireEvent.change(grupo.getByLabelText('Dia'), { target: { value: '1' } })
    fireEvent.change(grupo.getByLabelText('Das (hora)'), { target: { value: '19' } })
    fireEvent.change(grupo.getByLabelText('Até (hora)'), { target: { value: '20' } })
    fireEvent.click(grupo.getByRole('button', { name: 'Adicionar janela' }))
    expect(grupo.getAllByLabelText('Dia')).toHaveLength(2)
    fireEvent.click(grupo.getAllByRole('button', { name: 'Remover janela' })[1]!)
    fireEvent.click(grupo.getByRole('button', { name: 'Salvar horários' }))
    await waitFor(() =>
      expect(api.gravarJanelasDePico).toHaveBeenCalledWith('youtube', [
        { dia: 1, inicio: 19, fim: 20 },
      ]),
    )
    expect(await screen.findByRole('status')).toBeTruthy()
  })

  it('rf11_janela_invalida_nao_salva', async () => {
    instalar()
    render(<TabelaDePicoPanel />)
    const grupo = await rede('YouTube')
    const salvar = grupo.getByRole('button', { name: 'Salvar horários' })
    for (const fim of ['10', '25', '', '10.5']) {
      fireEvent.change(grupo.getByLabelText('Até (hora)'), { target: { value: fim } })
      expect(salvar.hasAttribute('disabled')).toBe(true)
    }
  })

  it('rf11_restaura_o_padrao', async () => {
    const api = instalar()
    render(<TabelaDePicoPanel />)
    const grupo = await rede('YouTube')
    fireEvent.change(grupo.getByLabelText('Das (hora)'), { target: { value: '3' } })
    fireEvent.click(grupo.getByRole('button', { name: 'Restaurar padrão' }))
    await waitFor(() => expect(api.restaurarPicoPadrao).toHaveBeenCalledWith('youtube'))
    await waitFor(() =>
      expect((grupo.getByLabelText('Das (hora)') as HTMLInputElement).value).toBe('10'),
    )
  })

  it('rf11_erro_ao_salvar_aparece_na_tela', async () => {
    instalar({ gravarJanelasDePico: vi.fn().mockRejectedValue(new Error('422')) })
    render(<TabelaDePicoPanel />)
    fireEvent.click((await rede('YouTube')).getByRole('button', { name: 'Salvar horários' }))
    expect((await screen.findByRole('alert')).textContent).toContain('salvar')
  })

  it('rf11_aceitar_sugestao_atualiza_a_tabela_sem_perder_edicao_de_outra_rede', async () => {
    const depois = tabela('youtube', [
      { dia: 0, inicio: 8, fim: 9 },
      { dia: 6, inicio: 10, fim: 11 },
    ])
    const sugestao = { id: 4, dia: 0, hora: 8, mediaSlot: 2, mediaCanal: 1, amostras: 3 }
    instalar({
      lerTabelaDePicos: vi
        .fn()
        .mockResolvedValueOnce([youtube, tiktok])
        .mockResolvedValue([depois, tiktok]),
      listarSugestoesPico: vi.fn().mockResolvedValue({ items: [sugestao] }),
      decidirSugestaoPico: vi.fn().mockResolvedValue(sugestao),
    })
    render(
      <>
        <TabelaDePicoPanel />
        <SugestoesDePicoPanel />
      </>,
    )
    const outra = await rede('TikTok')
    fireEvent.change(outra.getByLabelText('Das (hora)'), { target: { value: '7' } })
    fireEvent.click(await screen.findByRole('button', { name: 'Aceitar' }))
    const grupo = await rede('YouTube')
    await waitFor(() => expect(grupo.getAllByLabelText('Dia')).toHaveLength(2))
    expect((outra.getByLabelText('Das (hora)') as HTMLInputElement).value).toBe('7')
  })

  it('rf11_o_main_valida_antes_de_chegar_ao_motor', () => {
    const canais = new Map<string, (event: unknown, ...args: unknown[]) => unknown>()
    const ipc: IpcMainLike = { handle: (canal, fn) => void canais.set(canal, fn) }
    const alvo = { ler: vi.fn(), gravar: vi.fn(), restaurar: vi.fn() }
    registerPeakTableHandlers(ipc, alvo)
    const gravar = canais.get(IPC_CHANNELS.gravarJanelasDePico)!
    const restaurar = canais.get(IPC_CHANNELS.restaurarPicoPadrao)!
    const janela = { dia: 0, inicio: 9, fim: 10 }

    for (const args of [
      ['facebook', [janela]],
      ['../x', [janela]],
      ['youtube', 'x'],
      ['youtube', [{ ...janela, dia: 7 }]],
      ['youtube', [{ ...janela, fim: 9 }]],
      ['youtube', [{ ...janela, fim: 25 }]],
      ['youtube', [{ ...janela, inicio: 1.5 }]],
      ['youtube', Array.from({ length: 169 }, () => janela)],
      ['youtube'],
    ]) {
      expect(() => gravar({}, ...args)).toThrow()
    }
    expect(() => restaurar({}, 'facebook')).toThrow()
    expect(alvo.gravar).not.toHaveBeenCalled()
    expect(alvo.restaurar).not.toHaveBeenCalled()

    void gravar({}, 'youtube', [janela])
    void restaurar({}, 'tiktok')
    expect(alvo.gravar).toHaveBeenCalledWith('youtube', [janela])
    expect(alvo.restaurar).toHaveBeenCalledWith('tiktok')
  })

  it('rf11_o_cliente_do_motor_usa_as_rotas_de_picos', async () => {
    const redeJson = { ...youtube, padrao: [] }
    const fetchImpl = vi.fn<typeof fetch>((url) =>
      Promise.resolve(
        new Response(
          JSON.stringify(String(url).endsWith('/peaks') ? { redes: [redeJson] } : redeJson),
        ),
      ),
    )
    const motor = new EngineHttp({ baseUrl: 'http://127.0.0.1:1', token: 't', fetch: fetchImpl })

    expect(await motor.lerTabelaDePicos()).toEqual([youtube])
    expect(await motor.gravarJanelasDePico('youtube', youtube.janelas)).toEqual(youtube)
    expect(await motor.restaurarPicoPadrao('youtube')).toEqual(youtube)

    expect(fetchImpl.mock.calls.map(([url, init]) => [init?.method, url, init?.body])).toEqual([
      ['GET', 'http://127.0.0.1:1/api/v1/peaks', undefined],
      [
        'PUT',
        'http://127.0.0.1:1/api/v1/peaks/youtube',
        JSON.stringify({ janelas: youtube.janelas }),
      ],
      ['POST', 'http://127.0.0.1:1/api/v1/peaks/youtube/restaurar', undefined],
    ])
  })
})

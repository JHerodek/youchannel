// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import { EngineHttp } from '../../src/main/engine/http'
import { type IpcMainLike, registerSettingsHandlers } from '../../src/main/ipc'
import { IPC_CHANNELS, type YouChannelApi } from '../../src/shared/ipc'
import { SettingsPage } from '../../src/renderer/src/features/settings/SettingsPage'

afterEach(() => {
  cleanup()
  Reflect.deleteProperty(window, 'youchannel')
})

/**
 * Caminho de produção: canal IPC com a validação do main e o cliente HTTP do motor. Só o
 * motor é simulado, e guarda a limpeza como "1"/"0", como o `settings_store` faz.
 */
function producao() {
  const valores: Record<string, string> = {
    // O motor sempre devolve todas as chaves; a de Windows entra para o formulário não a mudar.
    start_with_windows: 'true',
    cleanup_enabled: '1',
    cleanup_raw_to_trash: '0',
  }
  const corpos: unknown[] = []
  const motor = new EngineHttp({
    baseUrl: 'http://127.0.0.1:1',
    token: 'token-de-teste',
    fetch: (async (_url: unknown, init?: RequestInit) => {
      if (init?.method === 'PUT') {
        const corpo = JSON.parse(String(init.body)) as Record<string, unknown>
        corpos.push(corpo)
        for (const [chave, valor] of Object.entries(corpo)) {
          valores[chave] = String(valor) === 'true' ? '1' : '0'
        }
      }
      return new Response(JSON.stringify({ values: { ...valores } }), {
        headers: { 'content-type': 'application/json' },
      })
    }) as typeof fetch,
  })
  const handlers = new Map<string, (event: unknown, ...args: unknown[]) => unknown>()
  const ipc: IpcMainLike = { handle: (canal, listener) => void handlers.set(canal, listener) }
  registerSettingsHandlers(ipc, {
    ler: () => motor.lerConfiguracoes(),
    gravar: (mudancas) => motor.gravarConfiguracoes(mudancas),
    salvarChave: () => Promise.resolve(),
    baixarModelo: () => Promise.resolve({ jobId: 1 }),
  })
  const chamar = async (canal: string, ...args: unknown[]) => handlers.get(canal)?.({}, ...args)
  window.youchannel = {
    lerConfiguracoes: () => chamar(IPC_CHANNELS.lerConfiguracoes),
    gravarConfiguracoes: (mudancas: unknown) => chamar(IPC_CHANNELS.gravarConfiguracoes, mudancas),
  } as unknown as YouChannelApi
  return { chamar, corpos }
}

const caixa = async (nome: RegExp) =>
  (await screen.findByRole('checkbox', { name: nome })) as HTMLInputElement

describe('configuração da limpeza gravável pelo app (RF-21, RN-05)', () => {
  it('rf21_ipc_de_configuracoes_grava_e_le_de_volta_a_limpeza', async () => {
    const { chamar } = producao()
    await chamar(IPC_CHANNELS.gravarConfiguracoes, {
      cleanup_enabled: false,
      cleanup_raw_to_trash: true,
    })
    expect(await chamar(IPC_CHANNELS.lerConfiguracoes)).toEqual({
      values: { start_with_windows: 'true', cleanup_enabled: '0', cleanup_raw_to_trash: '1' },
    })
    await expect(
      chamar(IPC_CHANNELS.gravarConfiguracoes, { cleanup_raw_to_trash: 'sim' }),
    ).rejects.toThrow(/booleano/)
  })

  it('rn05_tela_mostra_o_padrao_e_salva_a_opcao_de_mandar_o_bruto_para_a_lixeira', async () => {
    const { corpos } = producao()
    render(<SettingsPage />)
    const limpeza = await caixa(/Apagar os arquivos gerados/)
    const lixeira = await caixa(/Lixeira/)
    expect([limpeza.checked, lixeira.checked]).toEqual([true, false])

    fireEvent.click(screen.getByRole('button', { name: 'Salvar configurações' }))
    expect(await screen.findByText('Nenhuma alteração para salvar.')).toBeTruthy()

    fireEvent.click(lixeira)
    fireEvent.click(screen.getByRole('button', { name: 'Salvar configurações' }))
    expect(await screen.findByText('Configurações salvas.')).toBeTruthy()
    await waitFor(() => expect(corpos).toEqual([{ cleanup_raw_to_trash: 'true' }]))
    expect([limpeza.checked, lixeira.checked]).toEqual([true, true])
  })
})

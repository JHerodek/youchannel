// R18-09: a ligação em src/main/index.ts, e não só a função reentregarAoTrocarProvedor: gravar o
// llm_provider pelo IPC entrega ao motor a chave guardada do provedor novo. Motor e cofre são falsos.
import { mkdtempSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { afterAll, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import { IPC_CHANNELS } from '../../src/shared/ipc'

type Handler = (evento: unknown, ...args: unknown[]) => unknown

const falsos = vi.hoisted(() => ({
  appData: '',
  handlers: new Map<string, (evento: unknown, ...args: unknown[]) => unknown>(),
  cofre: new Map<string, string>(),
  motor: {
    gravarConfiguracoes: vi.fn((mudancas: unknown) => Promise.resolve({ values: mudancas })),
    // Sem provedor salvo com chave: a subida do motor não entrega nada.
    lerConfiguracoes: vi.fn(() => Promise.resolve({ values: {} })),
    definirChaveLlm: vi.fn(() => Promise.resolve()),
  },
}))

vi.mock('electron', () => {
  class BrowserWindow {
    static getAllWindows(): BrowserWindow[] {
      return []
    }
    on = vi.fn()
    once = vi.fn()
    show = vi.fn()
    focus = vi.fn()
    hide = vi.fn()
    webContents = { send: vi.fn(), on: vi.fn(), once: vi.fn() }
    loadFile = vi.fn(() => Promise.resolve())
    loadURL = vi.fn(() => Promise.resolve())
  }
  class Tray {
    on = vi.fn()
    setToolTip = vi.fn()
    setContextMenu = vi.fn()
  }
  return {
    protocol: { registerSchemesAsPrivileged: vi.fn(), handle: vi.fn() },
    app: {
      requestSingleInstanceLock: () => true,
      whenReady: () => Promise.resolve(),
      on: vi.fn(),
      exit: vi.fn(),
      quit: vi.fn(),
      getPath: () => falsos.appData,
      getAppPath: () => falsos.appData,
      getVersion: () => '0.0.0',
      isPackaged: false,
    },
    BrowserWindow,
    Tray,
    Menu: { buildFromTemplate: vi.fn() },
    Notification: { isSupported: () => false },
    dialog: { showErrorBox: vi.fn(), showOpenDialog: vi.fn() },
    ipcMain: { handle: (canal: string, fn: Handler) => falsos.handlers.set(canal, fn) },
    safeStorage: {},
    shell: {},
  }
})
vi.mock('electron-updater', () => ({ autoUpdater: {} }))
vi.mock('../../src/main/vault/vault', () => ({
  Vault: class {
    get = (chave: string) => falsos.cofre.get(chave)
    set = (chave: string, valor: string) => void falsos.cofre.set(chave, valor)
    delete = (chave: string) => void falsos.cofre.delete(chave)
  },
}))
vi.mock('../../src/main/engine/http', () => ({
  EngineHttp: class {
    constructor() {
      return falsos.motor
    }
  },
}))
vi.mock('../../src/main/engine/system', () => ({ createSystemEngineDeps: () => ({}) }))
vi.mock('../../src/main/engine/lifecycle', () => ({
  superviseEngine: async (
    _deps: unknown,
    opcoes: { onReady: (handle: { port: number; token: string }) => Promise<void> },
  ) => {
    await opcoes.onReady({ port: 9, token: 't' })
    return { stop: () => Promise.resolve() }
  },
}))

const gravar = async (mudancas: Record<string, unknown>): Promise<unknown> => {
  const handler = falsos.handlers.get(IPC_CHANNELS.gravarConfiguracoes)
  if (!handler) throw new Error('o index.ts não registrou a gravação das configurações')
  return handler({}, mudancas)
}

describe('R18-09: ligação da chave do LLM no main', () => {
  beforeAll(async () => {
    falsos.appData = mkdtempSync(join(tmpdir(), 'r18-09-'))
    falsos.cofre.set('llm.openai', 'chave-o')
    vi.useFakeTimers()
    vi.stubEnv('YOUCHANNEL_FAKE_OAUTH', '1')
    await import('../../src/main/index')
    await vi.advanceTimersByTimeAsync(0)
  })

  afterAll(() => {
    vi.unstubAllEnvs()
    vi.useRealTimers()
    rmSync(falsos.appData, { recursive: true, force: true })
  })

  beforeEach(() => falsos.motor.definirChaveLlm.mockClear())

  it('r18_09_gravar_llm_provider_reentrega_a_chave_do_provedor_novo', async () => {
    await gravar({ llm_provider: 'openai' })

    expect(falsos.motor.gravarConfiguracoes).toHaveBeenCalledWith({ llm_provider: 'openai' })
    expect(falsos.motor.definirChaveLlm).toHaveBeenCalledExactlyOnceWith('chave-o', 'openai')
  })

  it('r18_09_gravar_outra_configuracao_nao_entrega_chave', async () => {
    await gravar({ llm_model: 'x' })

    expect(falsos.motor.definirChaveLlm).not.toHaveBeenCalled()
  })
})

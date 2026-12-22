// @vitest-environment jsdom
// R17-07: no Windows e no Linux, um diálogo com openFile e openDirectory vira seletor só de pasta.
// Cada botão precisa abrir o próprio diálogo (RF-01).
import { mkdtempSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { createElement } from 'react'
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import { ImportPage } from '../../src/renderer/src/features/import/ImportPage'
import type { YouChannelApi } from '../../src/shared/ipc'

type Canal = (event: unknown, ...args: unknown[]) => unknown

const falsos = vi.hoisted(() => ({
  appData: '',
  canais: new Map<string, (event: unknown, ...args: unknown[]) => unknown>(),
  api: undefined as unknown,
  showOpenDialog: vi.fn(),
}))

vi.mock('electron', () => {
  class BrowserWindow {
    static getAllWindows(): BrowserWindow[] {
      return []
    }
    webContents = { send: vi.fn(), on: vi.fn(), once: vi.fn(), setWindowOpenHandler: vi.fn() }
    on = vi.fn()
    once = vi.fn()
    show = vi.fn()
    focus = vi.fn()
    hide = vi.fn()
    loadFile = vi.fn(() => Promise.resolve())
    loadURL = vi.fn(() => Promise.resolve())
  }
  class Tray {
    constructor() {
      throw new Error('no tray in tests')
    }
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
    dialog: { showErrorBox: vi.fn(), showOpenDialog: falsos.showOpenDialog },
    ipcMain: { handle: (canal: string, ouvinte: Canal) => falsos.canais.set(canal, ouvinte) },
    ipcRenderer: {
      invoke: async (canal: string, ...args: unknown[]) => {
        const ouvinte = falsos.canais.get(canal)
        if (!ouvinte) throw new Error(`no handler for ${canal}`)
        return ouvinte({}, ...args)
      },
      on: vi.fn(),
      removeListener: vi.fn(),
    },
    contextBridge: {
      exposeInMainWorld: (_nome: string, api: unknown) => {
        falsos.api = api
      },
    },
    webUtils: { getPathForFile: vi.fn() },
    safeStorage: {},
    shell: {},
  }
})
vi.mock('electron-updater', () => ({ autoUpdater: {} }))
vi.mock('../../src/main/engine/system', () => ({ createSystemEngineDeps: () => ({}) }))
vi.mock('../../src/main/engine/lifecycle', () => ({
  superviseEngine: () => Promise.resolve({ stop: () => Promise.resolve() }),
}))

beforeAll(async () => {
  falsos.appData = mkdtempSync(join(tmpdir(), 'r17-07-'))
  vi.useFakeTimers()
  vi.stubEnv('YOUCHANNEL_FAKE_OAUTH', '1')
  try {
    await import('../../src/main/index')
    await import('../../src/preload/index')
    await vi.advanceTimersByTimeAsync(0)
  } finally {
    vi.unstubAllEnvs()
    vi.useRealTimers()
  }
})

afterAll(() => rmSync(falsos.appData, { recursive: true, force: true }))

beforeEach(() => {
  falsos.showOpenDialog.mockReset()
  falsos.showOpenDialog.mockResolvedValue({ canceled: true, filePaths: [] })
  window.youchannel = falsos.api as YouChannelApi
})

afterEach(() => {
  cleanup()
  Reflect.deleteProperty(window, 'youchannel')
})

async function propriedadesAoClicar(botao: string): Promise<unknown> {
  render(createElement(ImportPage))
  fireEvent.click(screen.getByRole('button', { name: botao }))
  await waitFor(() => expect(falsos.showOpenDialog).toHaveBeenCalledTimes(1))
  return falsos.showOpenDialog.mock.calls[0]![0]
}

describe('r17-07: seletores separados de arquivos e de pasta', () => {
  it('r17_07_rf01_botao_de_arquivos_abre_dialogo_sem_openDirectory', async () => {
    await expect(propriedadesAoClicar('Escolher arquivos')).resolves.toEqual({
      properties: ['openFile', 'multiSelections'],
    })
  })

  it('r17_07_rf01_botao_de_pasta_abre_dialogo_sem_openFile', async () => {
    await expect(propriedadesAoClicar('Escolher pasta')).resolves.toEqual({
      properties: ['openDirectory'],
    })
  })

  it.each(['videos:choose-items', 'videos:choose-folder'])(
    'r17_07_canal_%s_recusa_argumentos_sem_abrir_dialogo',
    (canal) => {
      const ouvinte = falsos.canais.get(canal)
      expect(ouvinte).toBeDefined()
      expect(() => ouvinte!({}, '/etc')).toThrow('não recebe argumentos')
      expect(falsos.showOpenDialog).not.toHaveBeenCalled()
    },
  )

  it.each(['videos:choose-items', 'videos:choose-folder'])(
    'r17_07_canal_%s_devolve_os_caminhos_e_vazio_ao_cancelar',
    async (canal) => {
      const ouvinte = falsos.canais.get(canal)
      expect(ouvinte).toBeDefined()
      await expect(ouvinte!({})).resolves.toEqual([])
      falsos.showOpenDialog.mockResolvedValue({ canceled: false, filePaths: ['/videos/a.mp4'] })
      await expect(ouvinte!({})).resolves.toEqual(['/videos/a.mp4'])
    },
  )
})

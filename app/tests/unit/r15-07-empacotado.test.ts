// R15-07: o app instalado não achava o ícone da bandeja dentro do app.asar e, com o erro, não
// registrava o IPC, não criava a janela e não subia o motor.
import { existsSync, mkdtempSync, readdirSync, readFileSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'
import { afterAll, describe, expect, it, vi } from 'vitest'

const APP = resolve(__dirname, '../..')

const falsos = vi.hoisted(() => ({
  appData: '',
  canais: [] as string[],
  janelas: 0,
  subidasDoMotor: 0,
}))

vi.mock('electron', () => {
  class BrowserWindow {
    static getAllWindows(): BrowserWindow[] {
      return []
    }
    webContents = { send: vi.fn(), on: vi.fn(), once: vi.fn(), setWindowOpenHandler: vi.fn() }
    constructor() {
      falsos.janelas += 1
    }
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
      throw new Error('Failed to load image from path')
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
    dialog: { showErrorBox: vi.fn(), showOpenDialog: vi.fn() },
    ipcMain: { handle: (canal: string) => falsos.canais.push(canal) },
    safeStorage: {},
    shell: {},
  }
})
vi.mock('electron-updater', () => ({ autoUpdater: {} }))
vi.mock('../../src/main/engine/system', () => ({ createSystemEngineDeps: () => ({}) }))
vi.mock('../../src/main/engine/lifecycle', () => ({
  superviseEngine: () => {
    falsos.subidasDoMotor += 1
    return Promise.resolve({ stop: () => Promise.resolve() })
  },
}))

/** Os itens de `files` no electron-builder.yml. */
function padroesDoPacote(): string[] {
  const yml = readFileSync(join(APP, 'electron-builder.yml'), 'utf8')
  const bloco = /^files:\n((?:[ \t]+.*\n)+)/m.exec(yml)?.[1] ?? ''
  return [...bloco.matchAll(/^[ \t]+-[ \t]+['"]?([^'"#\n]+?)['"]?[ \t]*$/gm)].map((m) => m[1]!)
}

function casa(padrao: string, caminho: string): boolean {
  const regex = padrao
    .replace(/[.+^${}()|[\]\\]/g, '\\$&')
    .replace(/\*\*|\*/g, (curinga) => (curinga === '**' ? '.*' : '[^/]*'))
  return new RegExp(`^${regex}$`).test(caminho)
}

/** Arquivos que o main abre de dentro do pacote: `join(app.getAppPath(), 'resources', ...)`. */
function assetsCarregadosPeloMain(): string[] {
  const raiz = join(APP, 'src/main')
  const fontes = readdirSync(raiz, { recursive: true, encoding: 'utf8' }).filter((f) =>
    f.endsWith('.ts'),
  )
  return fontes.flatMap((fonte) =>
    [
      ...readFileSync(join(raiz, fonte), 'utf8').matchAll(
        /app\.getAppPath\(\),\s*'resources',\s*'([^']+)'/g,
      ),
    ].map((m) => `resources/${m[1]}`),
  )
}

describe('r15-07: pacote instalado', () => {
  it('r15_07_todo_asset_que_o_main_carrega_vai_no_pacote', () => {
    const assets = assetsCarregadosPeloMain()
    const padroes = padroesDoPacote()

    expect(assets).toEqual(expect.arrayContaining(['resources/tray.png', 'resources/icon.png']))
    for (const asset of assets) {
      expect(existsSync(join(APP, asset)), `${asset} não existe`).toBe(true)
      expect(
        padroes.some((padrao) => casa(padrao, asset)),
        `${asset} fora de files`,
      ).toBe(true)
    }
  })

  it('r15_07_smoke_exige_o_motor_subido_pelo_app_instalado', () => {
    const workflow = readFileSync(join(APP, '../.github/workflows/release.yml'), 'utf8')
    const antesDoHealthCheck = workflow.split('$env:YOUCHANNEL_PORT')[0]!

    expect(antesDoHealthCheck).toContain("Name='youchannel_engine.exe'")
    expect(antesDoHealthCheck).toContain('ParentProcessId -eq $app.Id')
    expect(antesDoHealthCheck).toContain('O app instalado não subiu o motor')
  })
})

describe('r15-07: falha da bandeja', () => {
  afterAll(() => rmSync(falsos.appData, { recursive: true, force: true }))

  it('r15_07_bandeja_com_erro_nao_impede_ipc_janela_e_motor', async () => {
    falsos.appData = mkdtempSync(join(tmpdir(), 'r15-07-'))
    vi.useFakeTimers()
    vi.stubEnv('YOUCHANNEL_FAKE_OAUTH', '1')
    try {
      await import('../../src/main/index')
      await vi.advanceTimersByTimeAsync(0)
    } finally {
      vi.unstubAllEnvs()
      vi.useRealTimers()
    }

    expect(falsos.canais.length).toBeGreaterThan(0)
    expect(falsos.janelas).toBe(1)
    expect(falsos.subidasDoMotor).toBe(1)
    const log = readFileSync(join(falsos.appData, 'YouChannel/logs/app.log'), 'utf8')
    expect(log).toMatch(/ERRO bandeja não criada: .*Failed to load image/)
  })
})

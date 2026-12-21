// Escolhe como iniciar o motor: `uv run` em desenvolvimento, o executável do PyInstaller
// no app instalado (RP-03). Função pura, para ser testada sem processo.
import { join } from 'node:path'

export interface EngineLocation {
  /** `app.isPackaged`: true no instalador, false em `make dev`. */
  isPackaged: boolean
  /** Pasta `engine/` do repositório, usada em desenvolvimento. */
  devEngineDir: string
  /** `process.resourcesPath` do Electron: onde o instalador põe `engine/`. */
  resourcesPath: string
}

export interface EngineLaunchSpec {
  command: string
  args: readonly string[]
  cwd: string
  env: Record<string, string>
}

export function engineLaunchSpec(
  location: EngineLocation,
  port: number,
  token: string,
  baseEnv: NodeJS.ProcessEnv,
  platform: NodeJS.Platform = process.platform,
): EngineLaunchSpec {
  const env: Record<string, string> = {
    ...(baseEnv as Record<string, string>),
    YOUCHANNEL_PORT: String(port),
    YOUCHANNEL_SESSION_TOKEN: token,
  }

  if (location.isPackaged) {
    const pasta = join(location.resourcesPath, 'engine')
    const executavel = platform === 'win32' ? 'youchannel_engine.exe' : 'youchannel_engine'
    // FFmpeg empacotado em <resources>/ffmpeg (electron-builder.yml); sem isso o motor
    // cai no PATH e falha num Windows sem FFmpeg instalado. Valor do usuário prevalece.
    const sufixo = platform === 'win32' ? '.exe' : ''
    // Só caminhos (nada é executado aqui); `join` normaliza o separador.
    env.YOUCHANNEL_FFMPEG ||= join(location.resourcesPath, `ffmpeg/ffmpeg${sufixo}`)
    env.YOUCHANNEL_FFPROBE ||= join(location.resourcesPath, `ffmpeg/ffprobe${sufixo}`)
    return { command: join(pasta, executavel), args: [], cwd: pasta, env }
  }

  return {
    command: 'uv',
    args: ['run', 'python', '-m', 'youchannel_engine'],
    cwd: location.devEngineDir,
    env,
  }
}

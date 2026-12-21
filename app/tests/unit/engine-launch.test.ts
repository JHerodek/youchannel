import { join } from 'node:path'
import { describe, expect, it } from 'vitest'
import { engineLaunchSpec } from '../../src/main/engine/launch'

const DEV = { isPackaged: false, devEngineDir: '/repo/engine', resourcesPath: '/app/resources' }
const PACOTE = { isPackaged: true, devEngineDir: '/repo/engine', resourcesPath: '/app/resources' }

describe('RP-03: o main escolhe o motor certo para dev e para o instalador', () => {
  it('em desenvolvimento usa uv run na pasta engine/', () => {
    const spec = engineLaunchSpec(DEV, 8765, 'tok', { PATH: '/bin' }, 'linux')

    expect(spec.command).toBe('uv')
    expect(spec.args).toEqual(['run', 'python', '-m', 'youchannel_engine'])
    expect(spec.cwd).toBe('/repo/engine')
  })

  it('no app instalado roda o executável do PyInstaller nos recursos', () => {
    const spec = engineLaunchSpec(PACOTE, 8765, 'tok', {}, 'win32')

    expect(spec.command).toBe(join('/app/resources', 'engine', 'youchannel_engine.exe'))
    expect(spec.args).toEqual([])
    expect(spec.cwd).toBe(join('/app/resources', 'engine'))
  })

  it('no Linux o executável não tem extensão', () => {
    const spec = engineLaunchSpec(PACOTE, 8765, 'tok', {}, 'linux')

    expect(spec.command).toBe(join('/app/resources', 'engine', 'youchannel_engine'))
  })

  it('passa porta e token pelo ambiente, nunca pela linha de comando', () => {
    const spec = engineLaunchSpec(DEV, 8765, 'segredo', { PATH: '/bin' }, 'linux')

    expect(spec.env).toEqual({
      PATH: '/bin',
      YOUCHANNEL_PORT: '8765',
      YOUCHANNEL_SESSION_TOKEN: 'segredo',
    })
    expect(spec.args.join(' ')).not.toContain('segredo')
  })

  it('FC3-T05: no app instalado aponta o motor para o FFmpeg dos recursos', () => {
    const spec = engineLaunchSpec(PACOTE, 8765, 'tok', {}, 'win32')

    expect(spec.env.YOUCHANNEL_FFMPEG).toBe(join('/app/resources', 'ffmpeg', 'ffmpeg.exe'))
    expect(spec.env.YOUCHANNEL_FFPROBE).toBe(join('/app/resources', 'ffmpeg', 'ffprobe.exe'))
  })

  it('FC3-T05: respeita FFmpeg definido pelo usuário e não define nada em dev', () => {
    const user = engineLaunchSpec(
      PACOTE,
      1,
      't',
      { YOUCHANNEL_FFMPEG: 'C:/meu/ffmpeg.exe' },
      'win32',
    )
    expect(user.env.YOUCHANNEL_FFMPEG).toBe('C:/meu/ffmpeg.exe')
    expect(user.env.YOUCHANNEL_FFPROBE).toBe(join('/app/resources', 'ffmpeg', 'ffprobe.exe'))

    const dev = engineLaunchSpec(DEV, 1, 't', {}, 'linux')
    expect(dev.env.YOUCHANNEL_FFMPEG).toBeUndefined()
  })
})

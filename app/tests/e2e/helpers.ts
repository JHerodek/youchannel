import { execFileSync } from 'node:child_process'
import { mkdtempSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

// Vídeo e pasta gerados aqui, sem mídia real no repositório (.claude/rules/testing.md).
export function pastaComVideoSintetico(): string {
  const pasta = mkdtempSync(join(tmpdir(), 'yc-e2e-'))
  execFileSync(
    'ffmpeg',
    [
      '-y',
      '-loglevel',
      'error',
      '-f',
      'lavfi',
      '-i',
      'testsrc=duration=2:size=320x240:rate=10',
      '-f',
      'lavfi',
      '-i',
      'sine=frequency=440:duration=2',
      '-shortest',
      '-c:v',
      'libx264',
      '-pix_fmt',
      'yuv420p',
      '-c:a',
      'aac',
      join(pasta, 'aula.mp4'),
    ],
    { timeout: 60_000 },
  )
  writeFileSync(join(pasta, 'notas.txt'), 'não é vídeo')
  return pasta
}

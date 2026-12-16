import { execFileSync } from 'node:child_process'
import { mkdtempSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

// Vídeo e pasta gerados aqui, sem mídia real no repositório (.claude/rules/testing.md).
// `identificador` dá nome e frequência de áudio próprios: o motor guarda os itens entre execuções
// e deduplica pelo hash do arquivo, então cada teste precisa de um vídeo diferente.
export function pastaComVideoSintetico(identificador?: string): string {
  const pasta = mkdtempSync(join(tmpdir(), 'yc-e2e-'))
  const frequencia = identificador ? 300 + ((identificador.length * 37 + Date.now()) % 500) : 440
  const nome = identificador ? `aula-${identificador}.mp4` : 'aula.mp4'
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
      `sine=frequency=${frequencia}:duration=2`,
      '-shortest',
      '-c:v',
      'libx264',
      '-pix_fmt',
      'yuv420p',
      '-c:a',
      'aac',
      join(pasta, nome),
    ],
    { timeout: 60_000 },
  )
  writeFileSync(join(pasta, 'notas.txt'), 'não é vídeo')
  return pasta
}

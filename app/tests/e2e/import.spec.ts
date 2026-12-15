import { _electron as electron, expect, test } from '@playwright/test'
import { execFileSync } from 'node:child_process'
import { mkdtempSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

// Vídeo e pasta gerados aqui, sem mídia real no repositório (.claude/rules/testing.md).
function pastaComVideoSintetico(): string {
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

test('rf01_escolher_pasta: importa a pasta escolhida pelo seletor e lista o que foi ignorado', async () => {
  const pasta = pastaComVideoSintetico()
  const app = await electron.launch({ args: [join(__dirname, '..', '..')] })
  try {
    // O diálogo nativo do SO é substituído pela pasta de teste; o resto é o fluxo real.
    await app.evaluate(({ dialog }, caminho) => {
      dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [caminho] })
    }, pasta)

    const window = await app.firstWindow()
    await expect(window.getByText('Motor pronto', { exact: true })).toBeVisible({ timeout: 30_000 })

    await window.getByRole('button', { name: 'Escolher arquivos ou pastas' }).click()

    await expect(window.getByRole('status').filter({ hasText: '1 vídeo importado' })).toBeVisible({
      timeout: 60_000,
    })
    await expect(window.getByText(/notas\.txt — /)).toBeVisible()
  } finally {
    await app.close()
  }
})

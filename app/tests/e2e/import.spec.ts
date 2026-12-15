import { _electron as electron, expect, test } from '@playwright/test'
import { join } from 'node:path'
import { pastaComVideoSintetico } from './helpers'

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

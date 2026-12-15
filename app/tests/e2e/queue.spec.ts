import { _electron as electron, expect, test } from '@playwright/test'
import { join } from 'node:path'
import { pastaComVideoSintetico } from './helpers'

const RAIZ_DO_APP = join(__dirname, '..', '..')

async function abrirApp(escolha: string) {
  const app = await electron.launch({ args: [RAIZ_DO_APP] })
  await app.evaluate(({ dialog }, caminho) => {
    dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [caminho] })
  }, escolha)
  const window = await app.firstWindow()
  await expect(window.getByText('Motor pronto', { exact: true })).toBeVisible({ timeout: 30_000 })
  return { app, window }
}

test('rf02_fila_sobrevive_reinicio: os jobs e seus estados continuam iguais depois de fechar e reabrir', async () => {
  const pasta = pastaComVideoSintetico()
  const primeira = await abrirApp(pasta)
  const fila = primeira.window.getByRole('region', { name: 'Fila' })

  await primeira.window.getByRole('button', { name: 'Escolher arquivos ou pastas' }).click()
  await expect(
    primeira.window.getByRole('status').filter({ hasText: '1 vídeo importado' }),
  ).toBeVisible({
    timeout: 60_000,
  })
  await expect(fila.getByRole('listitem').first()).toBeVisible({ timeout: 30_000 })

  // Espera a fila parar de mudar: nenhum job em espera ou em execução antes de fechar.
  await expect
    .poll(
      async () =>
        fila
          .getByRole('listitem')
          .allTextContents()
          .then(
            (linhas) => linhas.filter((l) => /Na fila|Em execução|Aguardando quota/.test(l)).length,
          ),
      {
        timeout: 60_000,
      },
    )
    .toBe(0)
  const antes = await fila.getByRole('listitem').allTextContents()
  await primeira.app.close()

  const segunda = await abrirApp(pasta)
  try {
    const filaDepois = segunda.window.getByRole('region', { name: 'Fila' })
    await expect(filaDepois.getByRole('listitem').first()).toBeVisible({ timeout: 30_000 })
    await expect
      .poll(async () => filaDepois.getByRole('listitem').allTextContents(), { timeout: 15_000 })
      .toEqual(antes)
  } finally {
    await segunda.app.close()
  }
})

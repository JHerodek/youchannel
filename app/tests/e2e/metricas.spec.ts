import { _electron as electron, expect, test } from '@playwright/test'
import { join } from 'node:path'

const RAIZ_DO_APP = join(__dirname, '..', '..')

async function abrirApp() {
  const env: Record<string, string> = {}
  for (const [chave, valor] of Object.entries(process.env)) {
    if (valor !== undefined) env[chave] = valor
  }
  const app = await electron.launch({
    args: [RAIZ_DO_APP],
    env: { ...env, YOUCHANNEL_FAKE_PIPELINE: '1' },
  })
  const window = await app.firstWindow()
  await expect(window.getByText('Motor pronto', { exact: true })).toBeVisible({ timeout: 30_000 })
  return { app, window }
}

test('rf26_painel: a tela Métricas enfileira a coleta e mostra o estado do motor', async () => {
  const { app, window } = await abrirApp()
  try {
    const painel = window.getByRole('region', { name: 'Métricas' })
    await expect(painel).toBeVisible()
    await painel.getByRole('button', { name: 'Atualizar métricas' }).click()
    await expect(painel.getByText('Coleta na fila. Acompanhe na aba Fila.')).toBeVisible({
      timeout: 15_000,
    })
  } finally {
    await app.close()
  }
})

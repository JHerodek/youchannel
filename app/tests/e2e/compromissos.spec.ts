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

test('rf30_compromisso_no_calendario: cria um compromisso pelo calendário e o vê no dia', async () => {
  const { app, window } = await abrirApp()
  // Título único: a base persiste entre execuções do mesmo HOME de teste.
  const titulo = `Gravação e2e ${Date.now()}`
  try {
    const calendario = window.getByRole('region', { name: 'Calendário' })
    await expect(calendario).toBeVisible()
    await calendario
      .getByRole('button', { name: /Criar compromisso em / })
      .first()
      .click()

    const formulario = window.getByRole('form', { name: /Novo compromisso em / })
    await expect(formulario).toBeVisible()
    await formulario.getByRole('textbox').first().fill(titulo)
    await formulario.getByRole('button', { name: 'Salvar compromisso' }).click()

    await expect(formulario).toBeHidden({ timeout: 15_000 })
    await expect(calendario.locator('[data-compromisso]', { hasText: titulo })).toBeVisible({
      timeout: 15_000,
    })
  } finally {
    await app.close()
  }
})

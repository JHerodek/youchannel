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

test('rf14_historico_de_envio: a publicação de teste mostra o erro da tentativa da rede', async () => {
  const { app, window } = await abrirApp()
  try {
    const calendario = window.getByRole('region', { name: 'Calendário' })
    await calendario.getByRole('button', { name: 'Lista' }).click()

    // A suíte compartilha o HOME: há várias publicações com a mesma conta de teste.
    // Abre o histórico de cada uma até achar a tentativa com a cota excedida.
    const linhas = calendario
      .getByRole('listitem')
      .filter({ hasText: 'Conta da semente do calendário' })
    const erro = calendario.getByText('Cota diária da rede excedida. Nova tentativa amanhã.')

    const total = await linhas.count()
    let achou = false
    for (let i = 0; i < total && !achou; i += 1) {
      await linhas.nth(i).getByRole('button', { name: 'Ver histórico' }).click()
      achou = await erro.waitFor({ state: 'visible', timeout: 3_000 }).then(
        () => true,
        () => false,
      )
    }

    expect(achou).toBe(true)
    await expect(erro).toBeVisible()
    await expect(calendario.getByText(/Tentativa 1 · Aguardando quota/)).toBeVisible()
  } finally {
    await app.close()
  }
})

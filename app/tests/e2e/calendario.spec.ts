import { _electron as electron, expect, test } from '@playwright/test'
import { join } from 'node:path'

const RAIZ_DO_APP = join(__dirname, '..', '..')

// Modo de teste: o motor cria uma publicação agendada para daqui a 3 dias (semente de F3-3-T03).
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

function diaSeguinte(dia: string): string {
  const d = new Date(`${dia}T12:00:00Z`)
  d.setUTCDate(d.getUTCDate() + 1)
  return d.toISOString().slice(0, 10)
}

test('rf13_reagendar_no_calendario: mudar a data no calendário salva e aparece depois de reabrir', async () => {
  const primeira = await abrirApp()
  const destino = { dia: '' }
  try {
    const calendario = primeira.window.getByRole('region', { name: 'Calendário' })
    await calendario.getByRole('button', { name: 'Mês' }).click()

    // Só publicação que ainda pode mudar tem o campo habilitado (RF-13).
    const data = calendario.locator('input[type="date"]:not([disabled])').first()
    await expect(data).toBeVisible({ timeout: 30_000 })
    const diaAtual = await data.inputValue()
    destino.dia = diaSeguinte(diaAtual)
    await data.fill(destino.dia)

    await expect(
      calendario.locator(`[data-dia="${destino.dia}"] input[type="date"]`).first(),
    ).toHaveValue(destino.dia)
    await expect(calendario.getByRole('alert')).toHaveCount(0)
  } finally {
    await primeira.app.close()
  }

  const segunda = await abrirApp()
  try {
    const calendario = segunda.window.getByRole('region', { name: 'Calendário' })
    await calendario.getByRole('button', { name: 'Mês' }).click()
    await expect(
      calendario.locator(`[data-dia="${destino.dia}"] input[type="date"]`).first(),
    ).toHaveValue(destino.dia, { timeout: 30_000 })
  } finally {
    await segunda.app.close()
  }
})

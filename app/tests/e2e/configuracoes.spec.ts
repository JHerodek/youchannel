import { _electron as electron, expect, test } from '@playwright/test'
import { join } from 'node:path'

const RAIZ_DO_APP = join(__dirname, '..', '..')

async function abrirApp(extra: Record<string, string> = {}) {
  const env: Record<string, string> = {}
  for (const [chave, valor] of Object.entries(process.env)) {
    if (valor !== undefined) env[chave] = valor
  }
  const app = await electron.launch({ args: [RAIZ_DO_APP], env: { ...env, ...extra } })
  const window = await app.firstWindow()
  await expect(window.getByText('Motor pronto', { exact: true })).toBeVisible({ timeout: 30_000 })
  return { app, window }
}

test('rf22_config_persiste: fuso e modelo de transcrição continuam depois de reiniciar', async () => {
  const primeira = await abrirApp({ YOUCHANNEL_FAKE_PIPELINE: '1' })
  try {
    const config = primeira.window.getByRole('region', { name: 'Configurações' })
    await config.getByLabel('Fuso horário').selectOption('Europe/Lisbon')
    await config.getByLabel('Modelo de transcrição').selectOption('base')
    await config.getByRole('button', { name: 'Salvar configurações' }).click()
    await expect(config.getByRole('status')).toHaveText(/Configurações salvas\.|Nenhuma alteração/)
  } finally {
    await primeira.app.close()
  }

  const segunda = await abrirApp({ YOUCHANNEL_FAKE_PIPELINE: '1' })
  try {
    const config = segunda.window.getByRole('region', { name: 'Configurações' })
    await expect(config.getByLabel('Fuso horário')).toHaveValue('Europe/Lisbon')
    await expect(config.getByLabel('Modelo de transcrição')).toHaveValue('base')
    // Volta ao padrão para não afetar os outros testes.
    await config.getByLabel('Fuso horário').selectOption('America/Sao_Paulo')
    await config.getByLabel('Modelo de transcrição').selectOption('small')
    await config.getByRole('button', { name: 'Salvar configurações' }).click()
    await expect(config.getByRole('status')).toHaveText(/Configurações salvas\.|Nenhuma alteração/)
  } finally {
    await segunda.app.close()
  }
})

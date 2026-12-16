import { _electron as electron, expect, test } from '@playwright/test'
import { join } from 'node:path'

const RAIZ_DO_APP = join(__dirname, '..', '..')

test('rf07_conecta_tiktok_simulado: a conta do TikTok aparece conectada na tela Contas', async () => {
  // Modo de teste: o OAuth do TikTok é simulado e nenhum navegador ou rede é usado.
  const app = await electron.launch({
    args: [RAIZ_DO_APP],
    env: { ...process.env, YOUCHANNEL_FAKE_PIPELINE: '1', YOUCHANNEL_FAKE_OAUTH: '1' },
  })
  try {
    const window = await app.firstWindow()
    await expect(window.getByText('Motor pronto', { exact: true })).toBeVisible({ timeout: 30_000 })

    const contas = window.getByRole('region', { name: 'Contas' })
    await contas.getByRole('button', { name: 'Conectar TikTok' }).click()

    const linha = contas.getByRole('listitem').filter({ hasText: 'Conta TikTok' })
    await expect(linha).toBeVisible({ timeout: 15_000 })
    await expect(linha).toContainText('TikTok')
    await expect(linha).toContainText('Conectada')
  } finally {
    await app.close()
  }
})

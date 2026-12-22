import { _electron as electron, expect, test } from '@playwright/test'
import { join } from 'node:path'
import { pastaComVideoSintetico } from './helpers'

const RAIZ_DO_APP = join(__dirname, '..', '..')

// R18-10: só o app real prova que CSP, protocolo, token e Range deixam o <video> tocar e avançar.
test('r18_10_player_da_revisao_carrega_e_avanca_o_video', async () => {
  const nome = `player-${Date.now()}`
  const pasta = pastaComVideoSintetico(nome)
  const app = await electron.launch({
    args: [RAIZ_DO_APP],
    env: { ...process.env, YOUCHANNEL_FAKE_PIPELINE: '1' },
  })
  try {
    await app.evaluate(({ dialog }, caminho) => {
      dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [caminho] })
    }, pasta)
    const window = await app.firstWindow()
    await expect(window.getByText('Motor pronto', { exact: true })).toBeVisible({ timeout: 30_000 })
    await window.getByRole('button', { name: 'Escolher pasta' }).click()

    const revisao = window.getByRole('region', { name: 'Revisão' })
    const seletor = revisao.getByRole('combobox', { name: 'Vídeo a revisar' })
    const opcao = seletor.locator('option', { hasText: `aula-${nome}.mp4` })
    await expect(opcao).toHaveCount(1, { timeout: 60_000 })
    await seletor.selectOption((await opcao.getAttribute('value')) ?? '')

    const player = revisao.getByLabel('Vídeo que será publicado')
    await expect
      .poll(() => player.evaluate((v: HTMLVideoElement) => v.duration || 0), { timeout: 60_000 })
      .toBeGreaterThan(1)
    await player.evaluate((v: HTMLVideoElement) => {
      v.currentTime = 1.5
    })
    await expect
      .poll(() => player.evaluate((v: HTMLVideoElement) => !v.seeking && v.currentTime))
      .toBeCloseTo(1.5, 1)
  } finally {
    await app.close()
  }
})

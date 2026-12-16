import { _electron as electron, expect, test } from '@playwright/test'
import { join } from 'node:path'
import { pastaComVideoSintetico } from './helpers'

const RAIZ_DO_APP = join(__dirname, '..', '..')

// Motor com transcrição e LLM falsos; a etapa de quadros e capa (RF-20) liga só neste modo de teste.
async function abrirApp(escolha: string) {
  const app = await electron.launch({
    args: [RAIZ_DO_APP],
    env: {
      ...process.env,
      YOUCHANNEL_FAKE_PIPELINE: '1',
      YOUCHANNEL_FAKE_THUMBNAILS: '1',
    },
  })
  await app.evaluate(({ dialog }, caminho) => {
    dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [caminho] })
  }, escolha)
  const window = await app.firstWindow()
  await expect(window.getByText('Motor pronto', { exact: true })).toBeVisible({ timeout: 30_000 })
  return { app, window }
}

test('rf20_escolhe_capa: a capa aparece na Revisão e a escolha permanece após recarregar', async () => {
  test.setTimeout(240_000)
  const nome = `miniaturas-${Date.now()}`
  const pasta = pastaComVideoSintetico(nome)
  const { app, window } = await abrirApp(pasta)
  try {
    // Modo revisão: o modo automático agendaria sozinho e não mostraria a escolha.
    const config = window.getByRole('region', { name: 'Configurações' })
    await config.getByLabel('Revisão (eu aprovo cada vídeo)').check()
    await config.getByRole('button', { name: 'Salvar configurações' }).click()
    await expect(config.getByRole('status')).toHaveText(/Configurações salvas\.|Nenhuma alteração/)
    await window.getByRole('button', { name: 'Escolher arquivos ou pastas' }).click()
    await expect(window.getByRole('status').filter({ hasText: '1 vídeo importado' })).toBeVisible({
      timeout: 60_000,
    })

    const seletorDoVideo = window
      .getByRole('region', { name: 'Revisão' })
      .getByRole('combobox', { name: 'Vídeo a revisar' })
    const opcao = seletorDoVideo.locator('option', { hasText: `aula-${nome}.mp4` })
    await expect(opcao).toHaveCount(1, { timeout: 30_000 })
    const valorDoVideo = (await opcao.getAttribute('value')) ?? ''

    // Os quadros são gerados em segundo plano: a Revisão lê a lista ao abrir o vídeo, então
    // recarrega e abre de novo até os botões de escolha aparecerem.
    const abrirRevisao = async () => {
      await window.reload()
      await expect(window.getByText('Motor pronto', { exact: true })).toBeVisible({
        timeout: 30_000,
      })
      const revisao = window.getByRole('region', { name: 'Revisão' })
      await revisao.getByRole('combobox', { name: 'Vídeo a revisar' }).selectOption(valorDoVideo)
      await expect(revisao.getByText('Pronto para revisão')).toBeVisible({ timeout: 90_000 })
      return revisao
    }
    await expect
      .poll(async () => (await abrirRevisao()).getByRole('button', { name: 'Usar esta' }).count(), {
        timeout: 150_000,
        intervals: [3_000],
      })
      .toBeGreaterThanOrEqual(1)

    const revisao = await abrirRevisao()
    const capa = revisao.getByRole('listitem').filter({ hasText: 'Capa' })
    await capa.getByRole('button', { name: 'Usar esta' }).click()
    await expect(capa.getByText('Escolhida')).toBeVisible({ timeout: 30_000 })

    const depois = await abrirRevisao()
    await expect(
      depois.getByRole('listitem').filter({ hasText: 'Capa' }).getByText('Escolhida'),
    ).toBeVisible()
  } finally {
    await app.close()
  }
})

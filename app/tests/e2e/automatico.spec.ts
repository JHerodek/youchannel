import { _electron as electron, expect, test } from '@playwright/test'
import { join } from 'node:path'
import { pastaComVideoSintetico } from './helpers'

const RAIZ_DO_APP = join(__dirname, '..', '..')

// Motor com transcrição e LLM falsos; conta do YouTube simulada (sem navegador nem rede).
async function abrirApp(escolha: string) {
  const app = await electron.launch({
    args: [RAIZ_DO_APP],
    env: { ...process.env, YOUCHANNEL_FAKE_PIPELINE: '1', YOUCHANNEL_FAKE_OAUTH: '1' },
  })
  await app.evaluate(({ dialog }, caminho) => {
    dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [caminho] })
  }, escolha)
  const window = await app.firstWindow()
  await expect(window.getByText('Motor pronto', { exact: true })).toBeVisible({ timeout: 30_000 })
  return { app, window }
}

test('rf06_modo_automatico_agenda: com conta YouTube conectada, o vídeo sai agendado sem aprovação', async () => {
  const nome = `automatico-${Date.now()}`
  const pasta = pastaComVideoSintetico(nome)
  const { app, window } = await abrirApp(pasta)
  try {
    const config = window.getByRole('region', { name: 'Configurações' })
    await config.getByLabel('Automático (agenda sem aprovação)').check()
    await config.getByRole('button', { name: 'Salvar configurações' }).click()
    await expect(config.getByRole('status')).toHaveText(/Configurações salvas\.|Nenhuma alteração/)

    const contas = window.getByRole('region', { name: 'Contas' })
    await contas.getByRole('button', { name: 'Conectar YouTube' }).click()
    await expect(contas.getByText('Canal de teste')).toBeVisible({ timeout: 15_000 })

    await window.getByRole('button', { name: 'Escolher arquivos ou pastas' }).click()
    await expect(window.getByRole('status').filter({ hasText: '1 vídeo importado' })).toBeVisible({
      timeout: 60_000,
    })

    const revisao = window.getByRole('region', { name: 'Revisão' })
    const seletor = revisao.getByRole('combobox', { name: 'Vídeo a revisar' })
    const opcao = seletor.locator('option', { hasText: `aula-${nome}.mp4` })
    await expect(opcao).toHaveCount(1, { timeout: 60_000 })
    await seletor.selectOption((await opcao.getAttribute('value')) ?? '')

    // Sem clique em aprovar: o motor agendou sozinho na próxima hora cheia.
    await expect(revisao.getByText(/^Aprovado/)).toBeVisible({ timeout: 120_000 })
    await expect(revisao.getByText(/Agendado para/)).toBeVisible()
  } finally {
    // Volta ao modo de revisão para os demais testes.
    const config = window.getByRole('region', { name: 'Configurações' })
    await config.getByLabel('Revisão (eu aprovo cada vídeo)').check()
    await config.getByRole('button', { name: 'Salvar configurações' }).click()
    await app.close()
  }
})

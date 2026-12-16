import { _electron as electron, expect, test } from '@playwright/test'
import { mkdtempSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { pastaComVideoSintetico } from './helpers'

const RAIZ_DO_APP = join(__dirname, '..', '..')

test('rf06_modo_automatico_agenda: com conta YouTube conectada, o vídeo sai agendado sem aprovação', async () => {
  test.setTimeout(240_000)
  const nome = `automatico-${Date.now()}`
  const pasta = pastaComVideoSintetico(nome)
  // Banco limpo: a Lista só mostra as publicações deste teste (a semente do modo de teste fica de fora).
  const home = mkdtempSync(join(tmpdir(), 'youchannel-automatico-'))
  const app = await electron.launch({
    args: [RAIZ_DO_APP],
    env: { ...process.env, HOME: home, YOUCHANNEL_FAKE_PIPELINE: '1', YOUCHANNEL_FAKE_OAUTH: '1' },
  })
  try {
    await app.evaluate(({ dialog }, caminho) => {
      dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [caminho] })
    }, pasta)
    const window = await app.firstWindow()
    await expect(window.getByText('Motor pronto', { exact: true })).toBeVisible({ timeout: 30_000 })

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

    // Sem clique em aprovar: o motor agenda sozinho. Vale qualquer estado: perto da hora cheia a
    // publicação de teste já pode ter saído. A Lista não atualiza sozinha (F3-3-T03),
    // então a leitura recarrega a janela.
    const lerAgendadas = async (): Promise<number> => {
      await window.reload()
      await expect(window.getByText('Motor pronto', { exact: true })).toBeVisible({
        timeout: 30_000,
      })
      const calendario = window.getByRole('region', { name: 'Calendário' })
      await calendario.getByRole('button', { name: 'Lista' }).click()
      const textos = await calendario.getByRole('listitem').allTextContents()
      return textos.filter((texto) => texto.startsWith('YouTube') && !texto.includes('semente'))
        .length
    }
    await expect
      .poll(lerAgendadas, { timeout: 150_000, intervals: [3_000] })
      .toBeGreaterThanOrEqual(1)
  } finally {
    await app.close()
  }
})

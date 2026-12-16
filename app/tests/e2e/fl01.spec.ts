import { _electron as electron, expect, test } from '@playwright/test'
import { join } from 'node:path'
import { jobsDaFila, pastaComVideoSintetico, publicacoesNovas } from './helpers'

const RAIZ_DO_APP = join(__dirname, '..', '..')

// FL-01 (EF): do vídeo bruto à publicação, com YouTube e LLM simulados e a janela aberta.
// Modo automático: a revisão manual já tem e2e próprio (review.spec.ts).
test('fl01_do_video_a_publicacao: importa, gera metadados, agenda e publica no YouTube simulado', async () => {
  test.setTimeout(240_000)
  const nome = `fl01-${Date.now()}`
  const pasta = pastaComVideoSintetico(nome)
  const app = await electron.launch({
    args: [RAIZ_DO_APP],
    env: { ...process.env, YOUCHANNEL_FAKE_PIPELINE: '1', YOUCHANNEL_FAKE_OAUTH: '1' },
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

    const fila = window.getByRole('region', { name: 'Fila' })
    const jaExistiam = new Set(
      (await jobsDaFila(fila))
        .filter((j) => /^Publicação \d+$/.test(j.rotulo))
        .map((j) => j.rotulo),
    )

    await window.getByRole('button', { name: 'Escolher arquivos ou pastas' }).click()
    await expect(window.getByRole('status').filter({ hasText: '1 vídeo importado' })).toBeVisible({
      timeout: 60_000,
    })

    // Metadados gerados pelo LLM simulado e agendamento automático na revisão.
    const revisao = window.getByRole('region', { name: 'Revisão' })
    const seletor = revisao.getByRole('combobox', { name: 'Vídeo a revisar' })
    const opcao = seletor.locator('option', { hasText: `fl01-${nome.slice(5)}.mp4` })
    await expect(opcao).toHaveCount(1, { timeout: 60_000 })
    await seletor.selectOption((await opcao.getAttribute('value')) ?? '')
    // Sem a espera pelo rótulo "Aprovado": pela RF-21 o item vai a "concluído" logo após a
    // publicação, e a Revisão não mostra esse estado. A checagem abaixo cobre o resultado.

    // A publicação chega à fila e termina como concluída.
    await expect
      .poll(
        async () =>
          publicacoesNovas(await jobsDaFila(fila), jaExistiam).some((job) =>
            job.texto.includes('Concluído'),
          ),
        { timeout: 120_000 },
      )
      .toBe(true)
  } finally {
    await app.close()
  }
})

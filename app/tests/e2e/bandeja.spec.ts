import { _electron as electron, expect, test } from '@playwright/test'
import { join } from 'node:path'
import {
  fecharJanela,
  jobsDaFila,
  pastaComVideoSintetico,
  publicacoesNovas,
  reabrirJanela,
} from './helpers'

const RAIZ_DO_APP = join(__dirname, '..', '..')

test('rf15_fechar_janela_mantem_app_na_bandeja: fechar a janela esconde o app e o motor segue de pé', async () => {
  const app = await electron.launch({
    args: [RAIZ_DO_APP],
    env: { ...process.env, YOUCHANNEL_FAKE_PIPELINE: '1' },
  })
  try {
    const window = await app.firstWindow()
    await expect(window.getByText('Motor pronto', { exact: true })).toBeVisible({ timeout: 30_000 })

    await fecharJanela(app)

    // A janela fica escondida, mas o processo segue vivo (a bandeja mantém o app).
    await expect
      .poll(() =>
        app.evaluate(({ BrowserWindow }) =>
          BrowserWindow.getAllWindows().map((w) => w.isVisible()),
        ),
      )
      .toEqual([false])
    expect(app.process().exitCode).toBeNull()
  } finally {
    await app.close()
  }
})

test('rf15_publica_com_janela_fechada: com a janela fechada, o motor publica o vídeo agendado', async () => {
  test.setTimeout(240_000)
  const nome = `bandeja-${Date.now()}`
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
    await expect(fila).toBeVisible()
    const jaExistiam = new Set(
      (await jobsDaFila(fila))
        .filter((j) => /^Publicação \d+$/.test(j.rotulo))
        .map((j) => j.rotulo),
    )

    // Importa e fecha a janela: a partir daqui, só o motor trabalha.
    await window.getByRole('button', { name: 'Escolher arquivos ou pastas' }).click()
    await fecharJanela(app)
    await expect
      .poll(() =>
        app.evaluate(({ BrowserWindow }) =>
          BrowserWindow.getAllWindows().map((w) => w.isVisible()),
        ),
      )
      .toEqual([false])

    // Reabre a janela de tempos em tempos e procura um job de publicação novo, concluído.
    const prazo = Date.now() + 180_000
    let concluida = false
    while (!concluida && Date.now() < prazo) {
      await reabrirJanela(app)
      const janela = await app.firstWindow()
      const filaAberta = janela.getByRole('region', { name: 'Fila' })
      concluida = publicacoesNovas(await jobsDaFila(filaAberta), jaExistiam).some((job) =>
        job.texto.includes('Concluído'),
      )
      if (!concluida) {
        await fecharJanela(app)
        await new Promise((resolve) => setTimeout(resolve, 2000))
      }
    }
    expect(concluida).toBe(true)
  } finally {
    await app.close()
  }
})

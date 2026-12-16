import {
  _electron as electron,
  expect,
  test,
  type ElectronApplication,
  type Locator,
} from '@playwright/test'
import { join } from 'node:path'
import { pastaComVideoSintetico } from './helpers'

const RAIZ_DO_APP = join(__dirname, '..', '..')

test('rf15_fechar_janela_mantem_app_na_bandeja: fechar a janela esconde o app e o motor segue de pé', async () => {
  const app = await electron.launch({
    args: [RAIZ_DO_APP],
    env: { ...process.env, YOUCHANNEL_FAKE_PIPELINE: '1' },
  })
  try {
    const window = await app.firstWindow()
    await expect(window.getByText('Motor pronto', { exact: true })).toBeVisible({ timeout: 30_000 })

    await app.evaluate(({ BrowserWindow }) => {
      BrowserWindow.getAllWindows()[0]?.close()
    })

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

async function fecharJanela(app: ElectronApplication): Promise<void> {
  await app.evaluate(({ BrowserWindow }) => {
    BrowserWindow.getAllWindows()[0]?.close()
  })
}

// Mesmo caminho que um segundo lançamento do app usa: a instância aberta mostra a janela.
async function reabrirJanela(app: ElectronApplication): Promise<void> {
  await app.evaluate(({ app: aplicativo }) => {
    aplicativo.emit('second-instance', {}, [], '')
  })
}

interface JobDaFila {
  rotulo: string
  texto: string
}

// Jobs da fila: rótulo do progresso (ex.: "Publicação 12") e texto do item. O motor guarda os jobs
// entre execuções, então o teste olha só os jobs de publicação que não existiam antes da importação.
async function jobsDaFila(fila: Locator): Promise<JobDaFila[]> {
  return fila.getByRole('listitem').evaluateAll((itens) =>
    itens.map((item) => ({
      rotulo: item.querySelector('progress')?.getAttribute('aria-label') ?? '',
      texto: item.textContent ?? '',
    })),
  )
}

function publicacoesNovas(jobs: JobDaFila[], jaExistiam: Set<string>): JobDaFila[] {
  return jobs.filter((job) => /^Publicação \d+$/.test(job.rotulo) && !jaExistiam.has(job.rotulo))
}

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

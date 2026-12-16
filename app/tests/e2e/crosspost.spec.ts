import { _electron as electron, expect, test } from '@playwright/test'
import { mkdtempSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { pastaComVideoSintetico } from './helpers'

const RAIZ_DO_APP = join(__dirname, '..', '..')
const DUAS_HORAS_MS = 2 * 60 * 60 * 1000

// Horário da linha da Lista ("2026-12-16 14:00"); a diferença entre linhas não depende do fuso.
function horarioDaLinha(texto: string): number {
  const achado = texto.match(/(\d{4}-\d{2}-\d{2} \d{2}:\d{2})/)
  if (achado === null) throw new Error(`linha sem horário: ${texto}`)
  return Date.parse(`${achado[1].replace(' ', 'T')}:00Z`)
}

test('rf12_crosspost_em_tres_redes: o modo automático escalona YouTube, Instagram e TikTok de 2 em 2 h', async () => {
  test.setTimeout(240_000)
  const nome = `crosspost-${Date.now()}`
  const pasta = pastaComVideoSintetico(nome)
  // Banco limpo: sem publicações de outros testes na Lista.
  const home = mkdtempSync(join(tmpdir(), 'youchannel-crosspost-'))
  const app = await electron.launch({
    args: [RAIZ_DO_APP],
    env: {
      ...process.env,
      HOME: home,
      YOUCHANNEL_FAKE_PIPELINE: '1',
      YOUCHANNEL_FAKE_OAUTH: '1',
    },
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
    await contas.getByRole('button', { name: 'Conectar Instagram' }).click()
    await expect(contas.getByRole('listitem').filter({ hasText: 'Perfil de teste' })).toBeVisible({
      timeout: 15_000,
    })
    await contas.getByRole('button', { name: 'Conectar TikTok' }).click()
    await expect(contas.getByRole('listitem').filter({ hasText: 'Conta TikTok' })).toBeVisible({
      timeout: 15_000,
    })

    await window.getByRole('button', { name: 'Escolher arquivos ou pastas' }).click()
    await expect(window.getByRole('status').filter({ hasText: '1 vídeo importado' })).toBeVisible({
      timeout: 60_000,
    })

    // A Lista não atualiza sozinha (pendência de F3-3-T03): recarrega a janela a cada leitura.
    // Todos os estados contam: o item pode já ter sido publicado se o horário chegou.
    const lerLista = async (): Promise<Map<string, number[]>> => {
      await window.reload()
      await expect(window.getByText('Motor pronto', { exact: true })).toBeVisible({
        timeout: 30_000,
      })
      const calendario = window.getByRole('region', { name: 'Calendário' })
      await calendario.getByRole('button', { name: 'Lista' }).click()
      const textos = await calendario.getByRole('listitem').allTextContents()
      const porRede = new Map<string, number[]>()
      for (const rede of ['YouTube', 'Instagram', 'TikTok']) {
        porRede.set(rede, textos.filter((texto) => texto.startsWith(rede)).map(horarioDaLinha))
      }
      return porRede
    }

    await expect
      .poll(async () => (await lerLista()).get('Instagram')?.length ?? 0, {
        timeout: 150_000,
        intervals: [3_000],
      })
      .toBe(1)
    const porRede = await lerLista()
    expect(porRede.get('TikTok')).toHaveLength(1)

    // O YouTube tem também a publicação semeada do modo de teste (três dias à frente);
    // a do item é a mais cedo.
    const youtube = Math.min(...(porRede.get('YouTube') ?? []))
    const instagram = porRede.get('Instagram')?.[0] ?? Number.NaN
    const tiktok = porRede.get('TikTok')?.[0] ?? Number.NaN

    expect(instagram - youtube).toBe(DUAS_HORAS_MS)
    expect(tiktok - youtube).toBe(2 * DUAS_HORAS_MS)
  } finally {
    await app.close()
  }
})

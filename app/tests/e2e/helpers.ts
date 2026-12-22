import { execFileSync } from 'node:child_process'
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import type { ElectronApplication, Locator } from '@playwright/test'

// Vídeo e pasta gerados aqui, sem mídia real no repositório (.claude/rules/testing.md).
// `identificador` dá nome e frequência de áudio próprios: o motor guarda os itens entre execuções
// e deduplica pelo hash do arquivo, então cada teste precisa de um vídeo diferente.
export function pastaComVideoSintetico(identificador?: string): string {
  const pasta = mkdtempSync(join(tmpdir(), 'yc-e2e-'))
  const frequencia = identificador ? 300 + ((identificador.length * 37 + Date.now()) % 500) : 440
  const nome = identificador ? `aula-${identificador}.mp4` : 'aula.mp4'
  execFileSync(
    'ffmpeg',
    [
      '-y',
      '-loglevel',
      'error',
      '-f',
      'lavfi',
      '-i',
      'testsrc=duration=2:size=320x240:rate=10',
      '-f',
      'lavfi',
      '-i',
      `sine=frequency=${frequencia}:duration=2`,
      '-shortest',
      '-c:v',
      'libx264',
      '-pix_fmt',
      'yuv420p',
      '-c:a',
      'aac',
      join(pasta, nome),
    ],
    { timeout: 60_000 },
  )
  writeFileSync(join(pasta, 'notas.txt'), 'não é vídeo')
  return pasta
}

// Perfil limpo por teste: o motor guarda o banco, e o Electron o cofre e a trava de instância,
// dentro do HOME (XDG_CONFIG_HOME, se definido, aponta para fora dele). `remover` apaga tudo.
export function perfilTemporario(): { env: Record<string, string>; remover: () => void } {
  const home = mkdtempSync(join(tmpdir(), 'yc-e2e-perfil-'))
  const env: Record<string, string> = {}
  for (const [chave, valor] of Object.entries(process.env)) {
    if (valor !== undefined) env[chave] = valor
  }
  env.HOME = home
  env.XDG_CONFIG_HOME = join(home, '.config')
  return { env, remover: () => rmSync(home, { recursive: true, force: true, maxRetries: 3 }) }
}

export interface JobDaFila {
  rotulo: string
  texto: string
}

// Jobs da fila: rótulo do progresso (ex.: "Publicação 12") e texto do item. O motor guarda os jobs
// entre execuções, então o teste olha só os jobs de publicação que não existiam antes da importação.
export async function jobsDaFila(fila: Locator): Promise<JobDaFila[]> {
  return fila.getByRole('listitem').evaluateAll((itens) =>
    itens.map((item) => ({
      rotulo: item.querySelector('progress')?.getAttribute('aria-label') ?? '',
      texto: item.textContent ?? '',
    })),
  )
}

export function publicacoesNovas(jobs: JobDaFila[], jaExistiam: Set<string>): JobDaFila[] {
  return jobs.filter((job) => /^Publicação \d+$/.test(job.rotulo) && !jaExistiam.has(job.rotulo))
}

// Fecha a janela principal; o app segue na bandeja (RF-15).
export async function fecharJanela(app: ElectronApplication): Promise<void> {
  await app.evaluate(({ BrowserWindow }) => {
    BrowserWindow.getAllWindows()[0]?.close()
  })
}

// Mesmo caminho que um segundo lançamento do app usa: a instância aberta mostra a janela.
export async function reabrirJanela(app: ElectronApplication): Promise<void> {
  await app.evaluate(({ app: aplicativo }) => {
    aplicativo.emit('second-instance', {}, [], '')
  })
}

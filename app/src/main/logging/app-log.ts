// Log do processo main em `%APPDATA%/YouChannel/logs/app.log`, com rotação (RP-05).
import { appendFileSync, existsSync, mkdirSync, renameSync, rmSync, statSync } from 'node:fs'
import { join } from 'node:path'
import { redigir } from './redact'

export const APP_LOG_FILENAME = 'app.log'
export const APP_LOG_MAX_BYTES = 10 * 1024 * 1024
export const APP_LOG_BACKUP_COUNT = 5

export type NivelLog = 'info' | 'erro'

/** Pasta de logs dentro do diretório de dados do app (igual à do motor). */
export function pastaDeLogs(appDataDir: string): string {
  return join(appDataDir, 'YouChannel', 'logs')
}

export interface AppLogOptions {
  maxBytes: number
  copias: number
}

export class AppLog {
  private readonly pasta: string
  private readonly opcoes: AppLogOptions

  constructor(
    pasta: string,
    opcoes: AppLogOptions = { maxBytes: APP_LOG_MAX_BYTES, copias: APP_LOG_BACKUP_COUNT },
  ) {
    this.pasta = pasta
    this.opcoes = opcoes
  }

  /** Grava uma linha, redigida. Falha de disco não derruba o app: o log é melhor esforço. */
  escrever(nivel: NivelLog, mensagem: string, segredos: readonly string[] = []): void {
    const linha = `${new Date().toISOString()} ${nivel.toUpperCase()} ${redigir(mensagem, segredos)}\n`
    try {
      mkdirSync(this.pasta, { recursive: true })
      this.rotacionarSePreciso(Buffer.byteLength(linha, 'utf8'))
      appendFileSync(join(this.pasta, APP_LOG_FILENAME), linha, 'utf8')
    } catch {
      // Sem log não há o que fazer aqui; o app segue.
    }
  }

  private rotacionarSePreciso(proximosBytes: number): void {
    const arquivo = join(this.pasta, APP_LOG_FILENAME)
    const atual = existsSync(arquivo) ? statSync(arquivo).size : 0
    if (atual === 0 || atual + proximosBytes <= this.opcoes.maxBytes) return

    rmSync(`${arquivo}.${this.opcoes.copias}`, { force: true })
    for (let i = this.opcoes.copias - 1; i >= 1; i--) {
      const origem = `${arquivo}.${i}`
      if (existsSync(origem)) renameSync(origem, `${arquivo}.${i + 1}`)
    }
    renameSync(arquivo, `${arquivo}.1`)
  }
}

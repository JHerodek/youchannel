import { mkdtempSync, readdirSync, readFileSync, rmSync, statSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { APP_LOG_FILENAME, AppLog, pastaDeLogs } from '../../src/main/logging/app-log'
import { redigir } from '../../src/main/logging/redact'

let dir: string

beforeEach(() => {
  dir = mkdtempSync(join(tmpdir(), 'youchannel-log-'))
})

afterEach(() => {
  rmSync(dir, { recursive: true, force: true })
})

describe('RP-05: logs do app não guardam tokens nem chaves', () => {
  it('troca o segredo da sessão e os valores de Bearer e de chaves sensíveis', () => {
    const texto = redigir(
      'sessão segredo-123 Authorization: Bearer eyJ.abc api_key=CHAVE-9 usuario=joao',
      ['segredo-123'],
    )

    expect(texto).not.toContain('segredo-123')
    expect(texto).not.toContain('eyJ.abc')
    expect(texto).not.toContain('CHAVE-9')
    expect(texto).toContain('usuario=joao')
    expect(texto).toContain('[REDACTED]')
  })

  it('grava as linhas redigidas no app.log', () => {
    const log = new AppLog(dir)

    log.escrever('erro', 'motor: token=SEGREDO-X caiu', ['SEGREDO-X'])

    const conteudo = readFileSync(join(dir, APP_LOG_FILENAME), 'utf8')
    expect(conteudo).toContain('ERRO motor: token=[REDACTED] caiu')
    expect(conteudo).not.toContain('SEGREDO-X')
  })
})

describe('RP-05: rotação do app.log', () => {
  it('mantém o arquivo atual e as cópias até o limite, sem passar do limite', () => {
    const log = new AppLog(dir, { maxBytes: 300, copias: 2 })

    for (let i = 0; i < 60; i++) {
      log.escrever('info', `linha ${String(i).padStart(3, '0')} ${'x'.repeat(40)}`)
    }

    const arquivos = readdirSync(dir).sort()
    expect(arquivos).toEqual([APP_LOG_FILENAME, `${APP_LOG_FILENAME}.1`, `${APP_LOG_FILENAME}.2`])
    for (const nome of arquivos) {
      expect(statSync(join(dir, nome)).size).toBeLessThanOrEqual(300)
    }
  })

  it('não lança quando a pasta de logs não pode ser criada', () => {
    const bloqueio = join(dir, 'arquivo-no-lugar-da-pasta')
    writeFileSync(bloqueio, 'x')
    const log = new AppLog(join(bloqueio, 'logs'))

    expect(() => log.escrever('info', 'sem disco')).not.toThrow()
  })
})

describe('RP-05: pasta de logs fica em %APPDATA%/YouChannel/logs', () => {
  it('monta o caminho a partir do diretório AppData', () => {
    expect(pastaDeLogs(dir)).toBe(join(dir, 'YouChannel', 'logs'))
  })
})

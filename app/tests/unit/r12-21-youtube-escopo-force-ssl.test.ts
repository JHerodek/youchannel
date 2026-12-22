import { readdirSync, readFileSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { describe, expect, it } from 'vitest'
import { ESCOPOS_DA_AGENDA } from '../../src/main/conta/contaAgenda'
import { GoogleOAuth } from '../../src/main/oauth/google'
import type { Vault } from '../../src/main/vault/vault'

const PREFIXO = 'https://www.googleapis.com/auth/'

async function escoposDaUrlDeAutorizacao(): Promise<string[]> {
  let url: URL | undefined
  const oauth = new GoogleOAuth({
    clientId: 'client-id-publico',
    vault: {} as Vault,
    openExternal: (u) => {
      url = new URL(u)
    },
    fetch: async () => ({ ok: false, status: 500, json: async () => ({}) }),
    timeoutMs: 50,
  })
  await expect(oauth.connect()).rejects.toMatchObject({ codigo: 'tempo_esgotado' })
  return (url?.searchParams.get('scope') ?? '').split(' ')
}

describe('R12-21: escopos da conexão do YouTube', () => {
  it('r12-21-url pede youtube.upload e youtube.force-ssl', async () => {
    expect(await escoposDaUrlDeAutorizacao()).toEqual([
      `${PREFIXO}youtube.upload`,
      `${PREFIXO}youtube.force-ssl`,
      `${PREFIXO}yt-analytics.readonly`,
    ])
  })

  it('r12-21-a Agenda continua com os escopos dela', () => {
    expect(ESCOPOS_DA_AGENDA).toEqual([
      `${PREFIXO}youtube.upload`,
      `${PREFIXO}calendar.app.created`,
    ])
  })

  it('r12-21-os escopos do YouTube são escritos num só arquivo', () => {
    const raiz = resolve(__dirname, '../../src')
    const arquivos = readdirSync(raiz, { recursive: true, encoding: 'utf8' })
      .filter((nome) => /\.tsx?$/.test(nome))
      .filter((nome) => readFileSync(join(raiz, nome), 'utf8').includes(`${PREFIXO}youtube`))
    expect(arquivos.map((nome) => nome.replaceAll('\\', '/'))).toEqual(['main/oauth/google.ts'])
  })
})

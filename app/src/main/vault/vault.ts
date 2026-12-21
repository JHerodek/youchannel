// Cofre de segredos (RN-08): cifra com o `safeStorage` do Electron e grava só o texto cifrado.
// Nada de token vai ao SQLite, a log ou a arquivo em claro.
import { mkdirSync, readFileSync, renameSync, writeFileSync } from 'node:fs'
import { dirname } from 'node:path'

/** Parte do `safeStorage` do Electron que o cofre usa. */
export interface SafeStorageLike {
  isEncryptionAvailable(): boolean
  encryptString(texto: string): Buffer
  decryptString(cifrado: Buffer): string
}

export class VaultUnavailableError extends Error {
  constructor() {
    super('O cofre do sistema não está disponível para cifrar segredos.')
    this.name = 'VaultUnavailableError'
  }
}

type Conteudo = Record<string, string>

/** O que as classes de OAuth e a entrega por conta precisam do cofre (permite cofre com escopo). */
export interface VaultLike {
  get(chave: string): string | undefined
  set(chave: string, valor: string): void
  delete(chave: string): void
}

export class Vault implements VaultLike {
  constructor(
    private readonly storage: SafeStorageLike,
    private readonly arquivo: string,
  ) {}

  get(chave: string): string | undefined {
    return this.ler()[chave]
  }

  set(chave: string, valor: string): void {
    this.gravar({ ...this.ler(), [chave]: valor })
  }

  delete(chave: string): void {
    const atual = this.ler()
    if (!(chave in atual)) return
    const resto = { ...atual }
    delete resto[chave]
    this.gravar(resto)
  }

  private exigirCofre(): void {
    if (!this.storage.isEncryptionAvailable()) throw new VaultUnavailableError()
  }

  private ler(): Conteudo {
    this.exigirCofre()
    let base64: string
    try {
      base64 = readFileSync(this.arquivo, 'utf8')
    } catch (erro) {
      if ((erro as NodeJS.ErrnoException).code === 'ENOENT') return {}
      throw erro
    }
    return JSON.parse(this.storage.decryptString(Buffer.from(base64, 'base64'))) as Conteudo
  }

  private gravar(conteudo: Conteudo): void {
    this.exigirCofre()
    const cifrado = this.storage.encryptString(JSON.stringify(conteudo)).toString('base64')
    mkdirSync(dirname(this.arquivo), { recursive: true })
    const temporario = `${this.arquivo}.tmp`
    writeFileSync(temporario, cifrado, { mode: 0o600 })
    renameSync(temporario, this.arquivo)
  }
}

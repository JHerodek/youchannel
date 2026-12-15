// PKCE (RFC 7636) com o método S256, exigido pela doc do Google para app instalado.
import { createHash, randomBytes } from 'node:crypto'

const base64Url = (buffer: Buffer): string => buffer.toString('base64url')

export interface Pkce {
  verifier: string
  challenge: string
}

export function criarPkce(): Pkce {
  const verifier = base64Url(randomBytes(48))
  return { verifier, challenge: base64Url(createHash('sha256').update(verifier).digest()) }
}

export const criarState = (): string => base64Url(randomBytes(24))

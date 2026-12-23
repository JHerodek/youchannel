// Regras puras da tela Configurações (RF-22): quais campos o motor grava e quais mudaram.
import {
  CHAVES_DE_CONFIGURACAO,
  type ChaveDeConfiguracao,
  type MudancasDeConfiguracao,
} from '../../../../shared/ipc'

/** Fusos oferecidos; o motor aceita qualquer fuso IANA válido (RN-09). */
export const FUSOS_SUGERIDOS: readonly string[] = [
  'America/Sao_Paulo',
  'America/Manaus',
  'Europe/Lisbon',
  'America/New_York',
  'Europe/London',
]

/** Idiomas oferecidos para transcrição e metadados; `auto` segue o idioma detectado. */
export const IDIOMAS: readonly string[] = ['auto', 'pt', 'en', 'es']

export function ehChavePersistida(chave: string): chave is ChaveDeConfiguracao {
  return (CHAVES_DE_CONFIGURACAO as readonly string[]).includes(chave)
}

/**
 * Só o que mudou em relação ao que o motor devolveu. O booleano do início com o Windows
 * chega como texto ("true"/"false") do motor e como booleano da tela.
 */
export function mudancasAlteradas(
  original: Record<string, string>,
  atual: Partial<Record<ChaveDeConfiguracao, string | boolean>>,
): MudancasDeConfiguracao {
  const mudancas: MudancasDeConfiguracao = {}
  for (const chave of CHAVES_DE_CONFIGURACAO) {
    const valorAtual = atual[chave]
    if (valorAtual === undefined) continue
    const texto = typeof valorAtual === 'boolean' ? String(valorAtual) : valorAtual
    let anterior = original[chave] ?? ''
    // A limpeza chega do motor como "1"/"0".
    if (typeof valorAtual === 'boolean' && (anterior === '1' || anterior === '0')) {
      anterior = String(anterior === '1')
    }
    if (anterior === texto) continue
    mudancas[chave] = valorAtual
  }
  return mudancas
}

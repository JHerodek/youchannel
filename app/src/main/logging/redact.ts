// Redação de segredos nos logs (RP-05). Espelha a do motor (engine/core/logging.py).
const REDACTED = '[REDACTED]'
const BEARER = /(bearer\s+)[A-Za-z0-9._~+/=-]+/gi
const CHAVE_SECRETA =
  /([\w-]*(?:token|secret|password|senha|api[_-]?key|chave)[\w-]*["']?\s*[=:]\s*["']?)[^\s"',;&]+/gi

/** Troca os segredos conhecidos e os valores de chaves sensíveis por `[REDACTED]`. */
export function redigir(texto: string, segredos: readonly string[] = []): string {
  let resultado = texto
  for (const segredo of segredos) {
    if (segredo) resultado = resultado.split(segredo).join(REDACTED)
  }
  return resultado.replace(BEARER, `$1${REDACTED}`).replace(CHAVE_SECRETA, `$1${REDACTED}`)
}

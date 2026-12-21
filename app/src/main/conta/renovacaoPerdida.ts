// Renovação de token que falhou de vez (revogado, expirado, invalid_grant): não adianta tentar de novo,
// a pessoa precisa reconectar a conta (R5-B5). Falha de rede ou temporária não entra aqui.
export function renovacaoPerdida(erro: unknown): boolean {
  if (typeof erro !== 'object' || erro === null) return false
  const e = erro as { codigo?: unknown; codigoMeta?: unknown; codigoTikTok?: unknown }
  return e.codigo === 'expirado' || e.codigoMeta === 'expirado' || e.codigoTikTok === 'expirado'
}

// IDs OAuth públicos (nenhum é segredo), embutidos no build pelo electron-vite (R15-09).

export const VARIAVEIS_DOS_IDS_OAUTH = [
  'MAIN_VITE_GOOGLE_CLIENT_ID',
  'MAIN_VITE_META_APP_ID',
  'MAIN_VITE_TIKTOK_CLIENT_KEY',
  'MAIN_VITE_OAUTH_CALLBACK_URL',
] as const

/**
 * Confere os IDs na hora do build. Com `exigir` (só o release), um ID vazio derruba o build;
 * sem ele (dev, build local e CI), só avisa.
 */
export function conferirIdsOAuth(env: Record<string, string>, exigir: boolean): void {
  const vazias = VARIAVEIS_DOS_IDS_OAUTH.filter((nome) => !env[nome]?.trim())
  if (vazias.length === 0) return
  const mensagem = `OAuth IDs are empty, account connection will not work: ${vazias.join(', ')}`
  if (exigir) throw new Error(mensagem)
  console.warn(mensagem)
}

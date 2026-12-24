// Valores fixados no build (R15-09): o app instalado não tem variáveis de ambiente.
// Cada chave é lida pelo nome: acessar `import.meta.env` inteiro embutiria o objeto todo no bundle.

export function idsOAuth() {
  return {
    googleClientId: import.meta.env.MAIN_VITE_GOOGLE_CLIENT_ID ?? '',
    metaAppId: import.meta.env.MAIN_VITE_META_APP_ID ?? '',
    tiktokClientKey: import.meta.env.MAIN_VITE_TIKTOK_CLIENT_KEY ?? '',
    callbackUrl: import.meta.env.MAIN_VITE_OAUTH_CALLBACK_URL ?? '',
  }
}

/** Chaves de `idsOAuth()` e os nomes com que elas são gravadas no motor (tela Configurações). */
export const CHAVES_DOS_IDS_NO_MOTOR = {
  googleClientId: 'oauth_google_client_id',
  metaAppId: 'oauth_meta_app_id',
  tiktokClientKey: 'oauth_tiktok_client_key',
  callbackUrl: 'oauth_callback_url',
} as const

export type IdsOAuth = ReturnType<typeof idsOAuth>

/**
 * Valor de cada ID: o digitado na tela (motor) quando não está vazio; senão o do build (R15-09).
 * Função pura, para testar sem Electron.
 */
export function mesclaIds(
  doBuild: IdsOAuth,
  doMotor: Record<string, string | undefined>,
): IdsOAuth {
  const resultado: IdsOAuth = { ...doBuild }
  for (const [campo, chave] of Object.entries(CHAVES_DOS_IDS_NO_MOTOR) as [
    keyof IdsOAuth,
    string,
  ][]) {
    const digitado = doMotor[chave]?.trim()
    if (digitado) resultado[campo] = digitado
  }
  return resultado
}

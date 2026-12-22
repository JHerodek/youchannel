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

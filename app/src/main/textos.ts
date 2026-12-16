// Textos em pt-BR do processo main (caixas de erro do sistema), centralizados (RNF-11).
export const TEXTOS_MAIN = {
  motorFalhouTitulo: 'YouChannel',
  motorFalhouMensagem:
    'O motor local não respondeu em 15 segundos. Feche o app e abra de novo; se o problema continuar, reinstale o app.',
  atualizacaoBaixadaTitulo: 'YouChannel',
  atualizacaoBaixadaMensagem: (versao: string): string =>
    `A versão ${versao} foi baixada e será instalada quando você fechar o app.`,
  bandeja: {
    abrir: 'Abrir YouChannel',
    sair: 'Sair do YouChannel',
    dica: {
      iniciando: 'YouChannel: iniciando o motor',
      pronto: 'YouChannel: motor pronto',
      falhou: 'YouChannel: o motor não iniciou',
    },
  },
} as const

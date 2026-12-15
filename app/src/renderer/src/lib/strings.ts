// Textos da interface em pt-BR, centralizados (RNF-11).
export const TEXTOS = {
  titulo: 'YouChannel',
  versao: (versao: string): string => `Versão ${versao}`,
  erroVersao: 'Não foi possível ler a versão do app.',
  motorIniciando: 'Iniciando o motor…',
  motorPronto: 'Motor pronto',
  motorFalhou: 'O motor não iniciou. Feche o app e abra de novo.',
  logoAlt: 'Logo do YouChannel',
  abrirPastaDeLogs: 'Abrir pasta de logs',
  erroAbrirPastaDeLogs: 'Não foi possível abrir a pasta de logs.',
  importar: {
    titulo: 'Importar vídeos',
    instrucao: 'Arraste arquivos ou pastas para cá, ou escolha no seletor.',
    soltarAqui: 'Solte para importar',
    escolher: 'Escolher arquivos ou pastas',
    importando: 'Importando…',
    progresso: (percentual: number): string => `${percentual}%`,
    concluido: (quantidade: number): string =>
      quantidade === 1 ? '1 vídeo importado' : `${quantidade} vídeos importados`,
    ignorados: 'Arquivos ignorados',
    nenhumIgnorado: 'Nenhum arquivo foi ignorado.',
    falhou: 'A importação falhou.',
    erroEnvio: 'Não foi possível iniciar a importação. Confira se o motor está pronto.',
  },
} as const

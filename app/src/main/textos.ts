// Textos em pt-BR do processo main (caixas de erro do sistema), centralizados (RNF-11).
export const TEXTOS_MAIN = {
  motorFalhouTitulo: 'YouChannel',
  motorFalhouMensagem:
    'O motor local não respondeu em 15 segundos. Feche o app e abra de novo; se o problema continuar, reinstale o app.',
  motorCaiuTitulo: 'YouChannel',
  motorCaiuMensagem:
    'O motor local parou de funcionar e não voltou após várias tentativas. Feche o app e abra de novo; se o problema continuar, reinstale o app.',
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
    resultado: {
      publicado: 'YouChannel: publicação concluída',
      falhou: 'YouChannel: uma publicação falhou',
    },
  },
  /** Avisos do sistema sobre publicações (RF-16). A rede aparece pelo nome de exibição. */
  publicacoes: {
    redes: { youtube: 'YouTube', instagram: 'Instagram', tiktok: 'TikTok' } as Record<
      string,
      string
    >,
    /** Usado quando o item chega sem nome: o ID interno não diz nada ao usuário (R12-7). */
    itemSemNome: 'Um vídeo',
    concluida: {
      titulo: 'Publicação concluída',
      mensagem: (item: string, rede: string): string => `${item} foi publicado no ${rede}.`,
      /** O TikTok só recebe `SELF_ONLY` até a auditoria do app (R11-6). */
      mensagemTikTok: (item: string, rede: string): string =>
        `${item} foi publicado no ${rede} como 'Só eu' (privado).`,
    },
    falha: {
      titulo: 'Falha na publicação',
      mensagem: (item: string, rede: string): string =>
        `${item} não foi publicado no ${rede}. Abra a Lista de publicações para ver o motivo.`,
    },
    atrasada: {
      titulo: 'Publicação atrasada',
      mensagem: (item: string, rede: string): string =>
        `${item} passou do horário previsto para o ${rede} e ainda não foi publicado. Abra a Lista para publicar agora ou remarcar.`,
    },
    requer_acao: {
      titulo: 'Publicação precisa da sua ação',
      mensagem: (item: string, rede: string): string =>
        `${item} não foi publicado no ${rede} porque a conta foi desconectada. Reconecte a conta em Contas e remarque a publicação.`,
      /** Conta em `requer_acao`: ninguém desconectou, o token se perdeu (R6-4). */
      mensagemConexaoPerdida: (item: string, rede: string): string =>
        `${item} não foi publicado no ${rede} porque a conexão com a conta expirou ou foi revogada. Reconecte a conta em Contas e remarque a publicação.`,
    },
  },
  /** Página exibida no navegador ao voltar do consentimento (RF-07). */
  oauth: {
    paginaRetorno: 'Pode fechar esta aba e voltar ao YouChannel.',
  },
  agendaGoogle: {
    tituloPergunta: 'Google Agenda: confirmação necessária',
    tituloAviso: 'Google Agenda: aviso',
    tituloAgendaAusente: 'Google Agenda: agenda apagada',
    tituloTokenPerdido: 'Google Agenda: reconexão necessária',
    mensagemTokenPerdido:
      'A conexão com o Google Agenda expirou ou foi revogada e a sincronização parou. Use o botão "Reconectar Google Agenda" no painel Google Agenda.',
    mensagemAgendaAusente:
      'A agenda "YouChannel" foi apagada no Google e a sincronização está pausada. Use o botão "Recriar agenda" no painel Google Agenda.',
  },
  lembreteCompromisso: {
    titulo: (titulo: string) => `Lembrete: ${titulo}`,
    mensagem: (horario: string) => `Começa às ${horario}.`,
  },
} as const

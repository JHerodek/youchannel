# Changelog

Formato baseado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/). As versões seguem [SemVer](https://semver.org/lang/pt-BR/).

## [Não lançado]

## [1.0.0-beta.1] - 2026-12-23

Primeira versão do canal de teste.

### Limites conhecidos

- O TikTok publica só como "Só eu" (privado) até a auditoria do app pela rede.
- Facebook e LinkedIn ainda não podem ser conectados; Kwai não é suportado.
- O instalador não tem assinatura de código: o Windows mostra o aviso do SmartScreen.
- O documento de privacidade é um rascunho, sem revisão jurídica.

### Migrações

- O banco recebe as migrações 0001 a 0020 na primeira abertura. O app copia o banco antes de migrar, e todas têm volta.

### Adicionado

- Base do app: Electron com React e TypeScript, com a janela, a tela inicial e o estado do motor (F1-1).
- CI Linux com lint, testes com cobertura mínima de 80% e e2e do Electron (F1-1).
- Identidade visual: ícone do app e da bandeja e logo na tela inicial, com o tema do sistema (F1-1).
- Motor local em FastAPI, em `127.0.0.1`, com token de sessão e erros no formato RFC 9457 (F1-1).
- Ciclo de vida do motor no app: porta livre, token, health check e encerramento ao sair (F1-2).
- Banco SQLite com Alembic e cópia de segurança antes de migrar, com restauração em caso de falha (F1-2).
- Logs locais do app e do motor com rotação e sem tokens nem chaves, e o botão "Abrir pasta de logs" (F1-2).
- Motor empacotado com PyInstaller e FFmpeg no instalador (F1-3).
- Workflow de release para Windows: instalador NSIS, smoke e rascunho de release (F1-3).
- Auto-update: checagem ao abrir e a cada 6 horas, instalação ao fechar com aviso (F1-3).
- Importação por arrastar e soltar, em lote, com aviso para vídeos longos ou grandes (RF-01).
- Transcrição local com faster-whisper e fila que sobrevive ao fechamento do app (RF-02, RF-03).
- Metadados por rede com Anthropic, OpenAI ou Google Gemini, só com texto (RF-04).
- Tela de revisão e modo automático (RF-05, RF-06).
- Corte de silêncios, reenquadramento para 9:16, legendas queimadas e capa (RF-17 a RF-20).
- Contas e publicação no YouTube, no Instagram e no TikTok (RF-07 a RF-10).
- Calendário, horários de pico, cross-posting, histórico de envio e notificações (RF-11 a RF-16).
- Limpeza dos arquivos gerados depois da publicação (RF-21).
- Métricas do YouTube e sugestões de horário (RF-26, RF-28).
- Compromissos com sincronização no Google Agenda (RF-30, RF-31).
- Coleta e análise de comentários do YouTube e do Instagram (RF-32 a RF-34).
- Licença GPL-3.0-or-later e textos de licença das dependências no instalador.

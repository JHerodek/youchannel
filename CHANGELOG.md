# Changelog

Formato baseado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/). As versões seguem [SemVer](https://semver.org/lang/pt-BR/).

## [Não lançado]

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

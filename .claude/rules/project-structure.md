# Estrutura do projeto

Padrão: convenção oficial de cada stack (layout do electron-vite no app; pacote Python em src layout com uv no motor; Cloudflare Worker com wrangler no serviço de callback). Monorepo com três partes. A árvore abaixo é a estrutura atual; código novo segue o mesmo lugar.

```
.
├── Makefile                    comandos únicos: install, dev, api, test, lint, build, dist
├── .env.example                nomes das variáveis, sem valores
├── .github/workflows/          ci.yml (Linux: lint, testes), release.yml (Windows: .exe + GitHub Release, na tag v*),
│                               oauth-callback.yml (deploy do Worker), medicao.yml (medição manual do RNF-04)
├── docs/                       EF, planos, registro de implantação e registros das redes; docs/manual/ é gerada pelo /documentar
├── scripts/                    utilitários de build: build-icons.py, fetch-ffmpeg.py
├── app/                        Electron + React + TS (pnpm)
│   ├── package.json
│   ├── electron.vite.config.ts
│   ├── electron-builder.yml    alvo Windows (nsis), publish: github
│   ├── src/
│   │   ├── main/               processo main: janela, bandeja, ciclo de vida do motor, cofre de tokens, OAuth, updater, notificações, IPC
│   │   ├── preload/            ponte IPC tipada (contextBridge); nada de Node exposto ao renderer
│   │   ├── renderer/src/       React: features/<feature>/, hooks/, lib/api/ (cliente gerado do OpenAPI por `make api`)
│   │   └── shared/             tipos e contratos IPC usados por main, preload e renderer
│   ├── resources/              ícones e marca; binários empacotados (ffmpeg) ficam fora do git, baixados no build
│   └── tests/                  unit/ (Vitest) e e2e/ (Playwright + Electron)
├── engine/                     motor Python (uv)
│   ├── pyproject.toml
│   ├── youchannel_engine.spec  empacotamento PyInstaller (onedir)
│   ├── alembic.ini
│   ├── migrations/             migrações Alembic (sempre com downgrade)
│   ├── src/youchannel_engine/
│   │   ├── main.py             app FastAPI (127.0.0.1, token por sessão)
│   │   ├── openapi_export.py   exporta o OpenAPI para o cliente do renderer (`make api`)
│   │   ├── api/v1/             rotas
│   │   ├── core/               config, logging, erros (RFC 9457)
│   │   ├── db/                 modelos e sessão SQLAlchemy
│   │   ├── jobs/               fila persistida em SQLite e workers
│   │   ├── pipeline/           importer/, transcribe/, metadata/, edit/, thumbnails/, automatico.py
│   │   ├── scheduler/          despacho, horários de pico, regras de cross-posting, lembretes; calendar_sync/ (Google Agenda)
│   │   ├── comments/           coleta e análise de comentários
│   │   └── publishers/         um adaptador por rede: base.py, youtube.py, instagram.py, tiktok.py…
│   └── tests/                  unit/, integration/, contract/ (mocks gravados das APIs), perf/ (medições), fixtures/ (vídeos sintéticos)
└── services/oauth-callback/    callback OAuth em Cloudflare Workers (pnpm, RN-15): só troca o código e devolve ao 127.0.0.1; sem armazenamento
    ├── package.json, wrangler.toml, tsconfig.json, vitest.config.ts
    ├── src/
    └── tests/
```

## Onde fica cada coisa
- Código novo de interface: `app/src/renderer/src/features/<feature>/`.
- Qualquer acesso a disco, sistema ou tokens no app: `app/src/main/`, exposto ao renderer só via `preload`.
- Regra de negócio e processamento: `engine/src/youchannel_engine/`, nunca no app.
- Testes ao lado da parte que testam (`app/tests`, `engine/tests`, `services/oauth-callback/tests`). Fixtures de vídeo: só arquivos pequenos e sintéticos gerados por FFmpeg, nunca vídeos reais.
- Scripts utilitários: `scripts/` na raiz.
- Documentação gerada (arquitetura, dados, API, ADRs, manual): `docs/manual/`. Documentos do ciclo (EF, planos, implantação): `docs/`; o detalhe das tarefas pendentes fica em `docs/tarefas/`.

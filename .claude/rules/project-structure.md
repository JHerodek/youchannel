# Estrutura do projeto

Padrão: convenção oficial de cada stack (layout do electron-vite no app; pacote Python em src layout com uv no motor). Monorepo com duas partes. A Fase 1 do plano cria esta estrutura; até lá, ela é o alvo.

```
.
├── Makefile                    comandos únicos: install, dev, test, lint, build, dist
├── .env.example                nomes das variáveis, sem valores
├── .github/workflows/          ci.yml (Linux: lint, testes) e release.yml (Windows: .exe + GitHub Release, na tag v*)
├── docs/                       EF, planos e registro de implantação (sem subpastas)
├── app/                        Electron + React + TS (pnpm)
│   ├── package.json
│   ├── electron.vite.config.ts
│   ├── electron-builder.yml    alvo Windows (nsis), publish: github
│   ├── src/
│   │   ├── main/               processo main: janela, bandeja, auto-start, ciclo de vida do motor, cofre de tokens, updater, IPC
│   │   ├── preload/            ponte IPC tipada (contextBridge); nada de Node exposto ao renderer
│   │   ├── renderer/src/       React: pages/, components/, features/<feature>/, hooks/, lib/api/ (cliente gerado do OpenAPI)
│   │   └── shared/             tipos e contratos IPC usados por main, preload e renderer
│   ├── resources/              ícones; binários empacotados (ffmpeg) ficam fora do git, baixados no build
│   └── tests/                  unit (Vitest) e e2e/ (Playwright + Electron)
├── engine/                     motor Python (uv)
└── services/oauth-callback/    callback OAuth em Cloudflare Workers (pnpm, RN-15): só troca o código e devolve ao 127.0.0.1; sem armazenamento
    ├── pyproject.toml
    ├── alembic.ini
    ├── migrations/             migrações Alembic (sempre com downgrade)
    ├── src/youchannel_engine/
    │   ├── main.py             app FastAPI (127.0.0.1, token por sessão)
    │   ├── api/v1/             rotas
    │   ├── core/               config, logging, erros (RFC 9457)
    │   ├── db/                 modelos e sessão SQLAlchemy
    │   ├── jobs/               fila persistida em SQLite e workers
    │   ├── pipeline/           transcribe/, metadata/, edit/, thumbnails/
    │   ├── scheduler/          calendário, horários de pico, regras de cross-posting
    │   ├── comments/           coleta (F6-2-T02) e análise (F6-2-T03) de comentários: coleta.py, youtube.py, analysis/
    │   └── publishers/         um adaptador por rede: base.py, youtube.py, instagram.py, tiktok.py…
    └── tests/                  unit/, integration/, contract/ (mocks gravados das APIs), fixtures/ (vídeos curtos sintéticos)
```

## Onde fica cada coisa
- Código novo de interface: `app/src/renderer/src/features/<feature>/`.
- Qualquer acesso a disco, sistema ou tokens no app: `app/src/main/`, exposto ao renderer só via `preload`.
- Regra de negócio e processamento: `engine/src/youchannel_engine/`, nunca no app.
- Testes ao lado da parte que testam (`app/tests`, `engine/tests`). Fixtures de vídeo: só arquivos pequenos e sintéticos gerados por FFmpeg, nunca vídeos reais.
- Scripts utilitários: `scripts/` na raiz, se necessário.

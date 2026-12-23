# Como contribuir

## Ambiente

Python 3.12 ou mais novo com `uv`, Node.js com `pnpm`, FFmpeg no `PATH`. No Linux, instale `libegl1` e `libgles2`. Depois:

```bash
make install
```

## Comandos

| Comando | O que faz |
|---|---|
| `make api` | Exporta o OpenAPI do motor e gera o cliente do app (`test`, `lint` e `build` já o rodam) |
| `make test` | pytest (cobertura mínima de 80%, sem os testes `slow`) e Vitest no app e no Worker |
| `make lint` | ruff, mypy, eslint, prettier e tsc |
| `make build` | Motor com PyInstaller e build do app |
| `make dev` | App em modo de desenvolvimento (precisa de tela; não verificado na nuvem) |

O instalador (`make dist`) roda só no CI Windows. Testes e2e do app: `app/tests/e2e` (em Linux sem tela, com `xvfb-run`).

## Padrões

- Código, arquivos e identificadores em inglês no código novo; parte do código atual tem nomes em português e fica como está. Documentação e textos da interface em português do Brasil; textos da interface centralizados.
- Estrutura: interface em `app/src/renderer`; disco, sistema e tokens em `app/src/main`; regra de negócio no motor. Detalhes em `.claude/rules/`.
- FFmpeg sempre com lista de argumentos e timeout; caminhos com `pathlib` ou `path.join`.
- Toda mudança de modelo do banco precisa de migração Alembic com `downgrade`.
- Segredos só em variáveis de ambiente ou no cofre; nunca no repositório.

## Testes

Todo critério de aceite da [especificação](docs/ESPECIFICACAO-FUNCIONAL.md) vira um teste, com o ID no nome (`test_rf03_...`). APIs de redes e de IA nunca são chamadas de verdade: use os contratos gravados em `engine/tests/contract/`. Vídeos de teste são gerados por FFmpeg. Correção de bug vem com teste de regressão.

## Branches, commits e PRs

- Branch: `<tipo>/<ID-da-tarefa>-<slug>`, a partir do topo da pilha.
- Commit: Conventional Commits, com o ID no fim (`feat(upload): ... [F2-1-T03]`).
- Cada tarefa vira um PR empilhado sobre o anterior, em rascunho. O merge é de baixo para cima, com CI verde ([regra da pilha](.claude/rules/pr-stack.md)). Sem force push nem push direto na `main`.
- Mudança de requisito passa pela especificação antes do código.

## Publicação

Ver [implantação](docs/IMPLANTACAO.md) e [configuração de implantação](.claude/skills/implantar/deploy-config.md).

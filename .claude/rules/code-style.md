# Estilo de código

O que o linter e o formatter impõem não se repete aqui: siga as configs.
- **engine/**: `ruff` (lint e format) e `mypy --strict` configurados em `engine/pyproject.toml`.
- **app/**: ESLint + Prettier (`app/eslint.config.*`, `app/.prettierrc`) e `tsc --noEmit` com `strict: true`.

Além disso:
- Identificadores, arquivos e mensagens de log em inglês; textos da interface em português do Brasil, centralizados (não espalhar strings).
- Electron: `contextIsolation: true`, `nodeIntegration: false`, `sandbox: true` no renderer. Cada canal IPC tem tipo em `app/src/shared/` e valida a entrada no main.
- Python: funções de I/O pesado são executadas pelos workers da fila; rotas da API só enfileiram e consultam estado.
- Chamadas a FFmpeg sempre com lista de argumentos (sem `shell=True`) e timeout.
- Caminhos de arquivo sempre com `pathlib`/`path.join`, nunca concatenando strings (Windows).

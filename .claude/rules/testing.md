# Testes

- **engine/**: pytest + pytest-cov. Cobertura mínima **80%** do código que os testes executam (falha o `make test` abaixo disso); arquivos que nenhum teste carrega não entram no cálculo. Pastas: `tests/unit`, `tests/integration`, `tests/contract`.
- **app/**: Vitest (+ Testing Library) para unidade; Playwright com Electron para e2e em `app/tests/e2e` (em Linux sem tela, com `xvfb-run`). Cobertura mínima **80%** no Vitest (medida só sobre o que os testes carregam).
- Todo critério de aceite da EF vira ao menos um teste automatizado; o nome do teste cita o ID (`test_rf03_...`).
- **APIs das redes e do LLM nunca são chamadas de verdade em teste.** Use os adaptadores com respostas gravadas em `engine/tests/contract/` (veja `platform-integrations.md`).
- Vídeos de teste: gerados por FFmpeg (`testsrc`, `sine`) em poucos segundos; nada de mídia real no repositório.
- Whisper em teste: modelo mínimo ou transcrição falsa injetada; teste lento marcado `@pytest.mark.slow` e fora do `make test` padrão.
- Correção de bug sempre com teste de regressão que falha antes e passa depois.
